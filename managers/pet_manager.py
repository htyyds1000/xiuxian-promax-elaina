# managers/pet_manager.py
import random
import time
from typing import Tuple, Dict, Optional
from ..data import DataBase
from ..models import Player

__all__ = ["PetManager"]

class PetManager:
    """灵兽管理器"""
    
    # 灵兽种类库
    PET_TYPES = {
        "火灵狐": {"desc": "攻击时附带灼烧，增加主人暴击率", "attr": "crit_rate", "val": 10},
        "冰晶兽": {"desc": "拥有极寒护盾，增加主人防御力", "attr": "defense", "val": 50},
        "噬金鼠": {"desc": "嗅觉敏锐，增加日常灵石掉落", "attr": "gold_bonus", "val": 0.1},
        "青龙幼崽": {"desc": "神兽血脉，全面增加主人属性", "attr": "all", "val": 20}
    }

    # v7.4：灵兽栏位与每日转移次数（可在配置页调整）
    DEFAULT_KENNEL_SIZE = 3
    DEFAULT_DAILY_TRANSFERS = 1

    def __init__(self, db: DataBase, storage_ring_mgr=None, config: dict = None):
        self.db = db
        # v3.40.2 修复：探险收取的掉落发放需要储物戒（此前未注入，命中掉落概率即 AttributeError，
        # 导致 8 小时探险成果丢失）
        self.storage_ring_mgr = storage_ring_mgr
        self.config = config or {}

    def _conf_int(self, key: str, default: int) -> int:
        try:
            from ..utils.conf import conf_int
            return max(0, conf_int(self.config, "PET_CONFIG", key, default))
        except Exception:
            return default

    @property
    def kennel_size(self) -> int:
        return max(1, self._conf_int("KENNEL_SIZE", self.DEFAULT_KENNEL_SIZE))

    @property
    def daily_transfers(self) -> int:
        return max(0, self._conf_int("DAILY_TRANSFERS", self.DEFAULT_DAILY_TRANSFERS))

    async def get_pet(self, user_id: str) -> Optional[Dict]:
        """获取**出战**灵兽（v7.4：多栏位后按 active=1 取；老数据无 active 时取 id 最小的一只）。"""
        try:
            async with self.db.conn.execute(
                "SELECT * FROM player_pets WHERE user_id = ? AND active = 1 ORDER BY id ASC LIMIT 1",
                (user_id,)
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    return dict(row)
        except Exception:
            pass  # 老库没有 active 列 → 回落
        async with self.db.conn.execute(
            "SELECT * FROM player_pets WHERE user_id = ? ORDER BY id ASC LIMIT 1", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def list_pets(self, user_id: str) -> list:
        """全部已契约灵兽（出战在前，其余按等级降序）。"""
        try:
            async with self.db.conn.execute(
                "SELECT * FROM player_pets WHERE user_id = ? ORDER BY active DESC, level DESC, id ASC",
                (user_id,)
            ) as cursor:
                return [dict(r) for r in await cursor.fetchall()]
        except Exception:
            async with self.db.conn.execute(
                "SELECT * FROM player_pets WHERE user_id = ? ORDER BY level DESC, id ASC", (user_id,)
            ) as cursor:
                return [dict(r) for r in await cursor.fetchall()]

    @staticmethod
    def _resolve_pet(pets: list, token: str) -> Optional[Dict]:
        """按编号（序号 1..N / 数据库 id）或道号外的灵兽名找一只。"""
        token = str(token or "").strip()
        if not token:
            return None
        if token.isdigit():
            idx = int(token)
            for i, p in enumerate(pets, 1):
                if i == idx:
                    return p
            for p in pets:
                if int(p.get("id", 0) or 0) == idx:
                    return p
        for p in pets:
            if p.get("pet_name") == token:
                return p
        return None

    async def _promote_any(self, user_id: str):
        """把剩余最高级的一只设为出战（删掉出战后调用）。"""
        pets = await self.list_pets(user_id)
        if not pets:
            return
        try:
            await self.db.conn.execute(
                "UPDATE player_pets SET active = CASE WHEN id = ? THEN 1 ELSE 0 END WHERE user_id = ?",
                (pets[0]["id"], user_id)
            )
            await self.db.conn.commit()
        except Exception:
            pass

    async def _pet_on_expedition(self, user_id: str) -> str:
        """正在探险的灵兽名字（没有则空串）。"""
        state = await self.get_expedition(user_id)
        if state and int(state.get("end_ts", 0)) > int(time.time()) - 1:
            return str(state.get("pet_name", ""))
        return ""

    async def adopt_pet(self, player: Player, pet_name: str) -> Tuple[bool, str]:
        """孵化/捕捉灵兽（v7.4：灵兽栏位制，可养多只并随时换养）"""
        if pet_name not in self.PET_TYPES:
            return False, f"❌ 未知的灵兽种类！可用灵兽：{', '.join(self.PET_TYPES.keys())}"

        cost = 100000
        if player.gold < cost:
            return False, f"❌ 捕捉【{pet_name}】需要 {cost:,} 灵石。"

        pets = await self.list_pets(player.user_id)
        if any(p.get("pet_name") == pet_name for p in pets):
            return False, f"❌ 你已经契约过【{pet_name}】了，同一只灵兽不能重复契约。"
        if len(pets) >= self.kennel_size:
            names = "、".join(p.get("pet_name", "?") for p in pets)
            return False, (
                f"❌ 灵兽栏已满（{len(pets)}/{self.kennel_size}）：{names}\n"
                f"💡 用 /灵兽换养 <名称|编号> 切换出战，或 /放生灵兽 腾出栏位")

        # v3.25.5 修复落库顺序：先 INSERT 占坑（UNIQUE 冲突→友好提示），
        # 再条件原子扣款（防透支）
        make_active = 1 if not pets else 0
        try:
            await self.db.conn.execute(
                "INSERT INTO player_pets (user_id, pet_name, pet_type, level, exp, active) "
                "VALUES (?, ?, ?, 1, 0, ?)",
                (player.user_id, pet_name, pet_name, make_active)
            )
            await self.db.conn.commit()
        except Exception as e:
            if "UNIQUE" in str(e):
                return False, f"❌ 你已经契约过【{pet_name}】了。"
            raise

        cursor = await self.db.conn.execute(
            "UPDATE players SET gold = gold - ? WHERE user_id = ? AND gold >= ?",
            (cost, player.user_id, cost)
        )
        await self.db.conn.commit()
        if cursor.rowcount == 0:
            # 扣款失败：释放占坑
            await self.db.conn.execute("DELETE FROM player_pets WHERE user_id = ?", (player.user_id,))
            await self.db.conn.commit()
            return False, f"❌ 灵石不足！捕捉【{pet_name}】需要 {cost:,} 灵石。"

        pet_info = self.PET_TYPES[pet_name]
        total = len(pets) + 1
        return True, (
            f"🎉 恭喜！你成功契约了【{pet_name}】！\n"
            f"特性：{pet_info['desc']}\n"
            f"灵兽栏：{total}/{self.kennel_size}"
            + ("（已自动出战）" if make_active else "（可用 /灵兽换养 切换出战）"))

    async def release_pet(self, player: Player) -> Tuple[bool, str]:
        """放生**出战**灵兽（v7.4：多栏位后只删这一只，并自动让下一只出战）"""
        pet = await self.get_pet(player.user_id)
        if not pet:
            return False, "❌ 你当前没有携带灵兽。"

        pet_name = pet["pet_name"]
        if pet.get("id"):
            await self.db.conn.execute("DELETE FROM player_pets WHERE id = ?", (pet["id"],))
        else:
            await self.db.conn.execute(
                "DELETE FROM player_pets WHERE user_id = ? AND pet_name = ?",
                (player.user_id, pet_name))
        await self.db.conn.commit()
        await self._promote_any(player.user_id)

        left = await self.list_pets(player.user_id)
        tail = (f"当前出战已切换为【{left[0]['pet_name']}】" if left else "灵兽栏已空，可以契约新灵兽了")
        return True, f"🕊️ 你已解开契约，将【{pet_name}】放归山林。\n{tail}"

    async def devour_pet(self, player: Player) -> Tuple[bool, str]:
        """吞噬**出战**灵兽（返还少量资源）"""
        pet = await self.get_pet(player.user_id)
        if not pet:
            return False, "❌ 你当前没有携带灵兽。"
            
        pet_name = pet["pet_name"]
        level = pet["level"]

        # 返还公式：每级返还 500 灵石，250 修为（相比10万的契约费，吞噬是巨亏的，防止刷资源）
        refund_gold = level * 500
        refund_exp = level * 250

        # v3.25.5 修复落库顺序：先原子发返还，后删灵兽（连接为 autocommit，
        # 原 DELETE 先行生效、若随后 update_player 抛异常则灵兽没了返还没到账）；
        # 且改用原子接口，不再整行覆写玩家快照
        await self.db.add_player_gold(player.user_id, refund_gold)
        await self.db.add_player_exp(player.user_id, refund_exp)
        if pet.get("id"):
            await self.db.conn.execute("DELETE FROM player_pets WHERE id = ?", (pet["id"],))
        else:
            await self.db.conn.execute(
                "DELETE FROM player_pets WHERE user_id = ? AND pet_name = ?",
                (player.user_id, pet_name))
        await self.db.conn.commit()
        await self._promote_any(player.user_id)

        left = await self.list_pets(player.user_id)
        tail = (f"当前出战已切换为【{left[0]['pet_name']}】" if left else "灵兽栏已空，可契约新灵兽")
        return True, (
            f"🩸 你运转魔功，强行吞噬了【{pet_name}】！\n"
            f"炼化获得：{refund_gold:,} 灵石，{refund_exp:,} 修为。\n（{tail}）")

    MAX_PET_LEVEL = 50
    FEED_EXP = 100          # 每次喂养 +100 经验

    def _feed_cost(self, level: int, cost_mult: float = 1.0) -> int:
        """单次喂养的灵石消耗（v7.4：默认 level×300，且**不再消耗修为**）。"""
        try:
            from ..utils.conf import conf_int
            per_level = max(1, conf_int(self.config, "VALUES", "PET_FEED_GOLD_PER_LEVEL", 300))
        except Exception:
            per_level = 300
        return max(1, int(int(level) * per_level * float(cost_mult or 1.0)))

    @staticmethod
    def _levelup_need(level: int) -> int:
        """该等级升到下一级所需经验（level×500）。"""
        return int(level) * 500

    async def _write_pet_progress(self, pet: Dict, level: int, exp: int):
        if pet.get("id"):
            await self.db.conn.execute(
                "UPDATE player_pets SET level = ?, exp = ? WHERE id = ?", (level, exp, pet["id"]))
        else:
            await self.db.conn.execute(
                "UPDATE player_pets SET level = ?, exp = ? WHERE user_id = ? AND pet_name = ?",
                (level, exp, pet.get("user_id"), pet.get("pet_name")))
        await self.db.conn.commit()

    async def feed_pet(self, player: Player, cost_mult: float = 1.0) -> Tuple[bool, str]:
        """喂养灵兽一次（v7.4：只花灵石，不再吞噬玩家修为）"""
        pet = await self.get_pet(player.user_id)
        if not pet:
            return False, "❌ 你还没有灵兽，请先捕捉。"

        if pet["level"] >= self.MAX_PET_LEVEL:
            return False, f"❌ 你的灵兽已经满级（Lv.{self.MAX_PET_LEVEL}）。"

        cost_gold = self._feed_cost(pet["level"], cost_mult)
        if player.gold < cost_gold:
            return False, f"❌ 灵石不足，喂养需要 {cost_gold:,} 灵石。"

        cursor = await self.db.conn.execute(
            "UPDATE players SET gold = gold - ? WHERE user_id = ? AND gold >= ?",
            (cost_gold, player.user_id, cost_gold)
        )
        if cursor.rowcount == 0:
            return False, f"❌ 灵石不足，喂养需要 {cost_gold:,} 灵石。"
        await self.db.conn.commit()

        new_exp = pet["exp"] + self.FEED_EXP
        new_level = pet["level"]
        if new_exp >= self._levelup_need(new_level):
            new_level += 1
            new_exp = 0
        await self._write_pet_progress(pet, new_level, new_exp)

        return True, (
            f"✨ 喂养成功！灵兽当前等级：Lv.{new_level} "
            f"(经验：{new_exp}/{self._levelup_need(new_level)})｜花费 {cost_gold:,} 灵石\n"
            f"💡 不想连点？用 /一键喂养灵兽 直接喂到升级")

    async def feed_pet_until_levelup(self, player: Player, cost_mult: float = 1.0) -> Tuple[bool, str]:
        """v7.4 一键喂养：连续喂养直到**本级经验攒满并升 1 级**（或灵石不足/满级）。

        一次性把整个过程的灵石算好、条件原子扣款，避免玩家连点几十次 /喂养灵兽。
        """
        pet = await self.get_pet(player.user_id)
        if not pet:
            return False, "❌ 你还没有灵兽，请先捕捉。"
        if pet["level"] >= self.MAX_PET_LEVEL:
            return False, f"❌ 你的灵兽已经满级（Lv.{self.MAX_PET_LEVEL}）。"

        level = int(pet["level"])
        exp = int(pet["exp"])
        need = self._levelup_need(level)
        remain = max(0, need - exp)
        feeds = max(1, (remain + self.FEED_EXP - 1) // self.FEED_EXP)
        unit = self._feed_cost(level, cost_mult)
        total = unit * feeds

        if player.gold < total:
            # 灵石不够喂满：按能喂的次数尽量喂，明确告知还差多少
            afford = player.gold // unit if unit else 0
            if afford <= 0:
                return False, (
                    f"❌ 灵石不足！一键喂到 Lv.{level + 1} 需要 {feeds} 次 × {unit:,} = {total:,} 灵石，"
                    f"你现在只有 {player.gold:,} 灵石。")
            feeds = afford
            total = unit * feeds
            short = True
        else:
            short = False

        cursor = await self.db.conn.execute(
            "UPDATE players SET gold = gold - ? WHERE user_id = ? AND gold >= ?",
            (total, player.user_id, total)
        )
        await self.db.conn.commit()
        if cursor.rowcount == 0:
            return False, f"❌ 灵石不足！需要 {total:,} 灵石。"

        new_level, new_exp = level, exp
        for _ in range(feeds):
            new_exp += self.FEED_EXP
            if new_exp >= self._levelup_need(new_level):
                new_level += 1
                new_exp = 0
        await self._write_pet_progress(pet, new_level, new_exp)

        leveled = new_level > level
        head = (f"✨ 一键喂养完成！【{pet['pet_name']}】Lv.{level} → Lv.{new_level}"
                if leveled else f"✨ 一键喂养：已喂 {feeds} 次")
        lines = [
            head,
            "━━━━━━━━━━━━━━━",
            f"喂养次数：{feeds} 次（每次 +{self.FEED_EXP} 经验）",
            f"花费灵石：{total:,}（{unit:,}/次）",
            f"当前进度：Lv.{new_level}（{new_exp}/{self._levelup_need(new_level)}）",
        ]
        if short:
            lines.append("⚠️ 灵石不足，本次未喂满本级；补足灵石后再发一次即可")
        return True, "\n".join(lines)

    async def transfer_pet_level(self, player: Player, src_token: str,
                                 dst_token: str) -> Tuple[bool, str]:
        """v7.4 灵兽等级转移：把源灵兽的等级「搬」到目标灵兽（源归 Lv.1），每日限次。

        用途：换新灵兽时不用重新培养。每日次数由 `PET_CONFIG.DAILY_TRANSFERS`（默认 1）控制。
        """
        pets = await self.list_pets(player.user_id)
        if len(pets) < 2:
            return False, (
                "❌ 等级转移需要至少两只灵兽。\n"
                f"💡 当前栏位：{len(pets)}/{self.kennel_size}，可用 /孵化灵兽 <名字> 再契约一只")

        src = self._resolve_pet(pets, src_token)
        dst = self._resolve_pet(pets, dst_token)
        if not src or not dst:
            names = "、".join(f"{i}.{p['pet_name']}(Lv.{p['level']})" for i, p in enumerate(pets, 1))
            return False, (
                f"❌ 未找到指定灵兽。用法：/灵兽转移等级 <源灵兽> <目标灵兽>\n"
                f"你的灵兽：{names}")
        if src["id"] == dst["id"]:
            return False, "❌ 不能把等级转移给自己。"
        if int(dst["level"]) >= int(src["level"]):
            return False, (
                f"❌ 目标【{dst['pet_name']}】已经是 Lv.{dst['level']}，不低于源【{src['pet_name']}】"
                f" Lv.{src['level']}，无需转移。")

        out_on_trip = await self._pet_on_expedition(player.user_id)
        for p in (src, dst):
            if out_on_trip and p.get("pet_name") == out_on_trip:
                return False, f"❌ 【{p['pet_name']}】正在外探险，先 /灵兽归来 收取后再转移。"

        # 每日次数（原子认领；失败回滚）
        limit = self.daily_transfers
        if limit > 0:
            key = f"pet_lv_transfer_{player.user_id}_{time.strftime('%Y%m%d')}"
            if not await self.db.ext.syscfg_claim_slot(key, limit):
                return False, f"❌ 今日等级转移次数已用尽（每日 {limit} 次），明日再来。"

        src_level, src_exp = int(src["level"]), int(src["exp"])
        dst_level, dst_exp = int(dst["level"]), int(dst["exp"])
        await self._write_pet_progress(dst, src_level, src_exp)
        await self._write_pet_progress(src, 1, 0)

        remaining = ""
        if limit > 0:
            used = await self.db.ext.syscfg_get_number(key)
            remaining = f"\n💡 今日剩余转移次数：{max(0, limit - used)}"

        return True, (
            f"🔄 灵兽等级转移完成！\n"
            f"━━━━━━━━━━━━━━━\n"
            f"【{src['pet_name']}】Lv.{src_level} → Lv.1（清空重修）\n"
            f"【{dst['pet_name']}】Lv.{dst_level} → Lv.{src_level}（经验 {src_exp}）\n"
            f"━━━━━━━━━━━━━━━{remaining}")

    async def swap_pet(self, player: Player, token: str = "") -> Tuple[bool, str]:
        """v7.4 灵兽换养：切换出战灵兽（各只等级/经验全部保留）。"""
        pets = await self.list_pets(player.user_id)
        if not pets:
            return False, "❌ 你还没有灵兽。发 /孵化灵兽 <名字> 契约一只。"
        if not token:
            names = "、".join(
                f"{i}.{p['pet_name']}(Lv.{p['level']}){'(出战中)' if p.get('active') else ''}"
                for i, p in enumerate(pets, 1))
            return False, (
                f"🐾【灵兽换养】你的灵兽：{names}\n"
                f"💡 用法：/灵兽换养 <名称|编号>，例如 /灵兽换养 2 或 /灵兽换养 火灵狐")

        target = self._resolve_pet(pets, token)
        if not target:
            names = "、".join(f"{i}.{p['pet_name']}" for i, p in enumerate(pets, 1))
            return False, f"❌ 未找到【{token}】。你的灵兽：{names}"
        if target.get("active"):
            return False, f"✅ 【{target['pet_name']}】已经在出战中了。"

        out_on_trip = await self._pet_on_expedition(player.user_id)
        if out_on_trip and target.get("pet_name") == out_on_trip:
            return False, f"❌ 【{target['pet_name']}】正在外探险，先 /灵兽归来 收取后再换养。"

        await self.db.conn.execute(
            "UPDATE player_pets SET active = CASE WHEN id = ? THEN 1 ELSE 0 END WHERE user_id = ?",
            (target["id"], player.user_id))
        await self.db.conn.commit()

        others = "、".join(
            f"{p['pet_name']}(Lv.{p['level']})" for p in pets if p.get("id") != target["id"])
        return True, (
            f"🔄 已换养！出战灵兽：【{target['pet_name']}】Lv.{target['level']}"
            f"（经验 {target['exp']}/{self._levelup_need(int(target['level']))}）\n"
            f"其余灵兽：{others or '无'}（等级进度均已保留）")

    # ===== v3.26.0 灵兽探险 =====

    EXPEDITION_HOURS = 8       # 探险时长
    EXP_KEY = "petexp_{uid}"   # 探险状态键（JSON）

    # 探险地点：收益侧重不同（gold/exp/item 概率）
    EXP_DESTS = {
        "万妖山脉": {"gold": (2000, 6000), "exp": (3000, 9000), "item": ("洗练石", 0.10)},
        "灵矿深处": {"gold": (6000, 15000), "exp": (1500, 4000), "item": ("强化石", 0.15)},
        "古修洞府": {"gold": (3000, 8000), "exp": (3000, 8000), "item": ("空间石", 0.08)},
        "灵草谷": {"gold": (2500, 7000), "exp": (2500, 7000), "item": ("引雷符", 0.12)},
        "天外陨星": {"gold": (1000, 4000), "exp": (2000, 6000), "item": ("护府令", 0.05)},
    }

    def _exp_key(self, uid: str) -> str:
        return self.EXP_KEY.format(uid=uid)

    async def get_expedition(self, uid: str) -> Optional[Dict]:
        """获取进行中/待收取的探险状态"""
        import json as _json
        raw = await self.db.ext.get_system_config(self._exp_key(uid))
        if not raw:
            return None
        try:
            data = _json.loads(raw)
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    async def start_expedition(self, player: Player, dest: str = "") -> Tuple[bool, str]:
        """派遣灵兽外出探险（8小时，随机或指定地点）"""
        import json as _json
        import random as _random

        pet = await self.get_pet(player.user_id)
        if not pet:
            return False, "❌ 你还没有灵兽，先 /孵化灵兽 <名> 契约一只。"

        existing = await self.get_expedition(player.user_id)
        now = int(time.time())
        if existing:
            if now < int(existing.get("end_ts", 0)):
                remain = int(existing["end_ts"]) - now
                return False, (
                    f"❌ 【{existing['pet_name']}】正在【{existing['dest']}】探险，"
                    f"还需 {remain // 3600} 小时 {(remain % 3600) // 60} 分钟。\n💡 /灵兽归来 到期收取"
                )
            return False, "⚠️ 上一次探险已结束，先 /灵兽归来 收取成果再派遣！"

        if dest and dest not in self.EXP_DESTS:
            return False, "❌ 未知探险地点。可选：" + " / ".join(self.EXP_DESTS.keys())
        dest = dest or _random.choice(list(self.EXP_DESTS.keys()))

        state = {
            "pet_id": pet.get("id"),
            "pet_name": pet["pet_name"],
            "pet_type": pet["pet_type"],
            "pet_level": pet["level"],
            "dest": dest,
            "start_ts": now,
            "end_ts": now + self.EXPEDITION_HOURS * 3600,
        }
        await self.db.ext.set_system_config(
            self._exp_key(player.user_id), _json.dumps(state, ensure_ascii=False)
        )
        return True, (
            f"🐾【灵兽探险】出发！\n"
            f"━━━━━━━━━━━━━━━\n"
            f"灵兽：【{pet['pet_name']}】(Lv.{pet['level']})\n"
            f"目的地：【{dest}】\n"
            f"时长：{self.EXPEDITION_HOURS} 小时\n"
            f"━━━━━━━━━━━━━━━\n"
            f"💡 到期后发送 /灵兽归来 收取收获（不同地点收益侧重不同）"
        )

    async def collect_expedition(self, player: Player) -> Tuple[bool, str]:
        """收取探险成果：灵石+修为（随宠物等级成长）+ 灵兽经验 + 概率物品"""
        import random as _random

        state = await self.get_expedition(player.user_id)
        if not state:
            return False, "❌ 你的灵兽没有在外探险。先 /灵兽派遣 出发！"
        now = int(time.time())
        if now < int(state.get("end_ts", 0)):
            remain = int(state["end_ts"]) - now
            return False, f"⏳ 【{state['pet_name']}】还在【{state['dest']}】游历，还需 {remain // 3600} 小时 {(remain % 3600) // 60} 分钟。"

        # 清理状态（一次性）
        await self.db.ext.delete_system_config(self._exp_key(player.user_id))

        dest_cfg = self.EXP_DESTS.get(state["dest"], self.EXP_DESTS["万妖山脉"])
        level = int(state.get("pet_level", 1))
        lv_mult = 1.0 + (level - 1) * 0.15  # 灵兽等级提升收获

        gold = int(_random.randint(*dest_cfg["gold"]) * lv_mult)
        exp = int(_random.randint(*dest_cfg["exp"]) * lv_mult)
        await self.db.add_player_gold(player.user_id, gold)
        await self.db.add_player_exp(player.user_id, exp)
        # v3.49.0 周报记录
        try:
            await self.db.ext.syscfg_adjust_number(f"weekly_expedition_{player.user_id}_{time.strftime('%G-W%V')}", 1)
        except Exception:
            pass

        # 灵兽经验 +100（与喂养一致，就地升级）
        # v7.4：按探险时记录的 pet_id 精确写回那一只（多栏位后不能按 user_id 一把梭）
        pet = None
        pets = await self.list_pets(player.user_id)
        if state.get("pet_id"):
            pet = next((p for p in pets if int(p.get("id", 0) or 0) == int(state["pet_id"])), None)
        if pet is None:
            pet = next((p for p in pets if p.get("pet_name") == state.get("pet_name")), None)
        pet_note = ""
        if pet and pet["pet_name"] == state.get("pet_name"):
            new_exp = pet["exp"] + self.FEED_EXP
            new_level = pet["level"]
            if new_exp >= self._levelup_need(new_level):
                new_level += 1
                new_exp = 0
            await self._write_pet_progress(pet, new_level, new_exp)
            if new_level > pet["level"]:
                pet_note = f"\n🎉 灵兽历练有成，升级至 Lv.{new_level}！"
            else:
                pet_note = f"\n🐾 灵兽经验 +{self.FEED_EXP}（{new_exp}/{self._levelup_need(new_level)}）"

        lines = [
            f"🐾【灵兽归来】{state['pet_name']} 自【{state['dest']}】满载而归！",
            "━━━━━━━━━━━━━━━",
            f"💰 灵石：+{gold:,}",
            f"📈 修为：+{exp:,}",
        ]
        if pet_note:
            lines.append(pet_note.strip())
        # 概率物品
        item_name, chance = dest_cfg["item"]
        ring = getattr(self, "storage_ring_mgr", None)
        if _random.random() < chance and ring:
            ok, _ = await ring.store_item(player, item_name, 1, silent=True)
            if ok:
                lines.append(f"🎁 意外收获：【{item_name}】x1（已存入储物戒）")
        lines.append("━━━━━━━━━━━━━━━")
        lines.append("💡 /灵兽派遣 可再次出发")
        return True, "\n".join(lines)

    def get_pet_combat_effects(self, pet: Optional[Dict]) -> dict:
        """获取灵兽提供的战斗特效"""
        if not pet:
            return {}
            
        pet_info = self.PET_TYPES.get(pet["pet_type"])
        if not pet_info:
            return {}
            
        level_mult = pet["level"] * 0.1
        base_val = pet_info["val"] * level_mult
        
        effects = {}
        if pet_info["attr"] == "crit_rate":
            effects["crit_rate"] = base_val
        elif pet_info["attr"] == "defense":
            effects["counter_damage"] = base_val / 5  # 转化为反伤
        elif pet_info["attr"] == "all":
            effects["crit_rate"] = base_val
            effects["lifesteal"] = base_val / 2
            
        return effects

    async def pet_coop_attack(self, pet: Optional[Dict], user_id: str = None) -> Tuple[bool, str, int]:
        """灵兽协战判定（每回合触发）；灵汐仙灵加成协战概率"""
        if not pet:
            return False, "", 0

        # 基础触发概率 20% + 等级加成 + 仙灵加成
        trigger_rate = 0.2 + (pet["level"] * 0.01)
        if user_id:
            try:
                from .social_manager import SocialManager
                comp_bonus = await SocialManager(self.db).companion_bonus_async(user_id, "pet")
                if comp_bonus > 0:
                    trigger_rate += comp_bonus * 0.5  # +5%起
            except Exception:
                pass
        
        if random.random() < trigger_rate:
            # 灵兽伤害基于主人境界（假设与玩家等级相关）
            damage_mult = pet["level"] * 0.5
            return True, f"🐾 【{pet['pet_name']}】扑向敌人，发起协同攻击！", damage_mult
            
        return False, "", 0