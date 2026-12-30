# managers/nest_defense_manager.py
"""妖兽巢穴入侵（v3.35.0 新玩法）：全服限时协力防御战

- 管理员 /开启巢穴入侵：30 分钟窗口，全服修士 /驰援巢穴 迎战浪潮妖兽
- 每场胜利的"镇压伤害"计入全服镇压值（原子数值累加，目标 = 全服玩家数 × 2000，下限 5 万）
- 镇压值达标 → 即刻胜利结算：全服每位修士 5000 灵石 + 8000 修为，贡献榜 Top3 追加洗练石
- 到期未达标 → 妖兽洗劫：全服灵石 -5%（下限保 1000）—— 群体共担，人人有责
- 状态 3 个键（nest_state JSON / nest_progress 数值 / nest_dmg_{eid}_{uid}），无新表；
  结算 CAS 抢占防双发；过期结算惰性触发（状态/驰援时检查）
"""

import json
import random
import time
from typing import Tuple, Optional

from ..compat.api import logger

from ..data.data_manager import DataBase
from ..models import Player

__all__ = ["NestDefenseManager"]


class NestDefenseManager:
    """妖兽巢穴：倾巢之下无完卵，驰援者功在千秋"""

    STATE_KEY = "nest_state"
    PROGRESS_KEY = "nest_progress"
    DURATION = 30 * 60
    PER_CAPITA = 2000
    MIN_TARGET = 50000
    DAILY_HUNTS = 3
    VICTORY_GOLD, VICTORY_EXP = 5000, 8000
    RAID_LOSS_RATE = 0.05
    MIN_KEEP = 1000

    WAVE_NAMES = ["妖潮先锋", "兽潮中军", "巢穴守卫", "狂暴妖将"]

    def __init__(self, db: DataBase, config_manager=None, storage_ring_mgr=None):
        self.db = db
        self.config_manager = config_manager
        self.storage_ring_mgr = storage_ring_mgr

    def _dmg_prefix(self, event_id: str) -> str:
        return f"nest_dmg_{event_id}_"

    async def get_state(self) -> Optional[dict]:
        raw = await self.db.ext.get_system_config(self.STATE_KEY)
        if not raw:
            return None
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else None
        except (json.JSONDecodeError, TypeError):
            return None

    async def start(self) -> Tuple[bool, str]:
        """管理员开启（CAS 防重复开启）"""
        existing = await self.get_state()
        if existing:
            # v7.5 修复：结算后 state 键不会被清掉（只写 open=False/settled=True），
            # 旧代码把残留 state 一律当成"进行中" → 一场结束后管理员再也开不了新一场。
            # 已结束/已过期/已结算的一律清掉再来。
            ended = (
                existing.get("settled")
                or existing.get("open") is False
                or time.time() > int(existing.get("end_ts", 0) or 0)
            )
            if not ended:
                return False, "❌ 妖兽巢穴入侵已在进行中！/巢穴状态 查看。"
            await self._cleanup_event(existing)
            if await self.get_state():
                return False, "❌ 上一场妖兽巢穴正在结算，请稍后再开启。"

        players = await self.db.get_all_players()
        target = max(self.MIN_TARGET, len(players) * self.PER_CAPITA)
        state = {
            "event_id": str(int(time.time())),
            "monster": random.choice(self.WAVE_NAMES),
            "end_ts": int(time.time()) + self.DURATION,
            "target": target,
        }
        claimed = await self.db.ext.syscfg_cas(
            self.STATE_KEY, json.dumps(state, ensure_ascii=False), None
        )
        if not claimed:
            return False, "❌ 开启失败（并发冲突），请重试。"
        await self.db.ext.set_system_config(self.PROGRESS_KEY, "0")
        return True, (
            "🐗【天道警示】妖兽巢穴异动，兽潮倾巢而出！\n"
            "━━━━━━━━━━━━━━━\n"
            f"👹 妖兽：{state['monster']} 率兽潮冲击修仙界！\n"
            f"⏳ 镇压窗口：30 分钟\n"
            f"🎯 全服镇压目标：{target:,} 点镇压值\n"
            "━━━━━━━━━━━━━━━\n"
            f"💡 全服修士 /驰援巢穴 迎战（每日{self.DAILY_HUNTS}次）！\n"
            "💡 镇压成功：全服 5000 灵石 + 8000 修为，贡献榜 Top3 追加洗练石\n"
            "💀 镇压失败：妖兽洗劫，全服灵石 -5%！"
        )

    @staticmethod
    def _settled_key(event_id) -> str:
        return f"nest_settled_{event_id}"

    async def _cleanup_event(self, state: dict):
        """清掉一场已结束活动的全部残留键（state / progress / 贡献分 / 次数）。"""
        event_id = state.get("event_id", "")
        for key in (self.STATE_KEY, self.PROGRESS_KEY):
            try:
                await self.db.ext.delete_system_config(key)
            except Exception:
                pass
        if event_id:
            try:
                await self.db.conn.execute(
                    "DELETE FROM system_config WHERE key LIKE ? OR key LIKE ?",
                    (f"{self._dmg_prefix(event_id)}%", f"nest_cnt_{event_id}_%"))
                await self.db.conn.commit()
            except Exception as e:
                logger.warning(f"[巢穴] 清理残留键失败: {e}")

    async def _settle(self, state: dict, success: bool) -> str:
        """一次性结算（胜利发奖 / 失败洗劫）。

        v7.5 修复（**全服灵石被磨成 1000 的元凶**）：
        原实现用 `STATE_KEY` 做 CAS —— `expect_old = json.dumps(state)`、
        `new_value = json.dumps({**state, "open": False})`。
        第一次结算后库里存的是带 `"open": false` 的 JSON；之后 `get_state()` 读到的 state
        本身就带 `open: false`，于是**新值与期望旧值完全相同**，`UPDATE ... WHERE value = ?`
        永远命中 → 每调用一次 `/巢穴状态` 或 `/驰援巢穴` 就再洗劫一次（全服 -5%），
        反复上百次就把所有人的灵石按 `MIN_KEEP` 压到 1000。
        现在改成用一次性的结算标记键做原子占位，天然幂等。
        """
        event_id = state.get("event_id", "")
        if state.get("settled") or state.get("open") is False:
            return ""                                  # 已经结算过，直接跳过
        claimed = await self.db.ext.syscfg_cas(self._settled_key(event_id), "1", None)
        if not claimed:
            return ""                                  # 并发/重复调用，只有第一个生效
        state = {**state, "open": False, "settled": True}
        try:
            await self.db.ext.set_system_config(
                self.STATE_KEY, json.dumps(state, ensure_ascii=False))
        except Exception:
            pass
        prefix = self._dmg_prefix(event_id)

        # 读取贡献榜（同时收集贡献者）
        ranking = []
        try:
            async with self.db.conn.execute(
                "SELECT key, value FROM system_config WHERE key LIKE ?", (prefix + "%",)
            ) as cursor:
                rows = await cursor.fetchall()
            for key, value in rows:
                uid = key[len(prefix):]
                try:
                    ranking.append((uid, int(value)))
                except (TypeError, ValueError):
                    continue
            ranking.sort(key=lambda x: -x[1])
        except Exception as e:
            logger.error(f"[巢穴] 贡献榜读取失败: {e}")

        if success:
            # 全服奖励
            try:
                cur = await self.db.conn.execute(
                    "UPDATE players SET gold = gold + ?, experience = experience + ?",
                    (self.VICTORY_GOLD, self.VICTORY_EXP)
                )
                await self.db.conn.commit()
                logger.info(
                    f"[巢穴] 全服发放镇压奖励：事件 {event_id}，每人 +{self.VICTORY_GOLD} 灵石，"
                    f"影响 {getattr(cur, 'rowcount', '?')} 名玩家")
            except Exception as e:
                logger.error(f"[巢穴] 全服发奖失败: {e}")
            extra = []
            medals = {0: ("🥇", 2), 1: ("🥈", 1), 2: ("🥉", 1)}
            for i, (uid, dmg) in enumerate(ranking[:3]):
                stones = medals[i][1]
                if self.storage_ring_mgr:
                    p = await self.db.get_player_by_id(uid)
                    if p:
                        await self.storage_ring_mgr.store_item(p, "洗练石", stones, silent=True)
                p = await self.db.get_player_by_id(uid)
                name = (p.user_name if p and p.user_name else uid[:8])
                extra.append(f"{medals[i][0]} {name}：镇压 {dmg:,} → 洗练石x{stones}")
            # 清理贡献键
            for uid, _ in ranking:
                await self.db.ext.delete_system_config(prefix + uid)
            await self.db.ext.delete_system_config(self.PROGRESS_KEY)
            lines = [
                "🎉【兽潮平定】全服修士同心，妖兽巢穴被彻底荡平！",
                f"🏆 全服每位修士获得：{self.VICTORY_GOLD:,} 灵石 + {self.VICTORY_EXP:,} 修为",
            ]
            lines.extend(extra)
            lines.append("💡 妖兽余孽已远遁，感谢每一位驰援的道友！")
            return "\n".join(lines)

        # 失败：全服洗劫（灵石 -5%，保底 1000）
        # v7.5：SQL 改成显式「保留比例」，并把比例夹在 (0, 0.5]，避免任何错算把全服洗成保底值；
        # 同时写审计日志（人数 + 比例），出事能在日志里直接定位。
        try:
            keep_rate = 1.0 - min(0.5, max(0.0, float(self.RAID_LOSS_RATE)))
            cur = await self.db.conn.execute(
                "UPDATE players SET gold = MAX(?, CAST(gold * ? AS INTEGER))",
                (int(self.MIN_KEEP), keep_rate)
            )
            await self.db.conn.commit()
            logger.info(
                f"[巢穴] 全服洗劫结算：事件 {event_id}，保留比例 {keep_rate:.2f}，"
                f"影响 {getattr(cur, 'rowcount', '?')} 名玩家（保底留存 {self.MIN_KEEP}）")
        except Exception as e:
            logger.error(f"[巢穴] 洗劫结算失败: {e}")
        for uid, _ in ranking:
            await self.db.ext.delete_system_config(prefix + uid)
        await self.db.ext.delete_system_config(self.PROGRESS_KEY)
        return (
            f"💀【妖兽洗劫】镇压失败！{state['monster']} 率兽潮洗劫了修仙界……\n"
            f"💸 全服修士灵石损失 {int(self.RAID_LOSS_RATE * 100)}%（保底留存 {self.MIN_KEEP:,}）\n"
            "💡 妖兽退去，下一次入侵请众志成城！"
        )

    async def _check_expire(self, state: dict) -> Optional[str]:
        """惰性过期结算（幂等：已结算过的活动不会再触发任何效果）"""
        if state.get("settled") or state.get("open") is False:
            return None
        if time.time() <= int(state.get("end_ts", 0)):
            return None
        progress = await self.db.ext.syscfg_get_number(self.PROGRESS_KEY)
        return await self._settle(state, progress >= int(state.get("target", 1)))

    async def contribute(self, player: Player) -> Tuple[bool, str]:
        """驰援巢穴：迎战浪潮妖兽，胜利的伤害计入镇压值"""
        uid = player.user_id
        state = await self.get_state()
        if not state:
            return False, "🌫 当前没有妖兽巢穴入侵。留意管理员开启！"
        expire_msg = await self._check_expire(state)
        if expire_msg:
            return True, expire_msg
        state = await self.get_state() or state
        if state.get("settled") or state.get("open") is False:
            return False, ("🌫 这场【妖兽巢穴入侵】已经结束了。\n"
                           "💡 等管理员开启新的一场再来驰援吧。")

        event_id = state["event_id"]
        if not await self.db.ext.syscfg_claim_slot(f"nest_cnt_{event_id}_{uid}", self.DAILY_HUNTS):
            return False, f"❌ 今日驰援次数已用尽（每日 {self.DAILY_HUNTS} 次）。"

        # 迎战浪潮妖兽（强度按境界 + 随机）
        try:
            from .combat_manager import CombatManager, CombatStats
            cm = CombatManager()
        except Exception as e:
            logger.error(f"[巢穴] 加载战斗组件失败: {e}")
            await self.db.ext.syscfg_adjust_number(f"nest_cnt_{event_id}_{uid}", -1)
            return False, "❌ 战场暂时关闭，请稍后再试。"

        hp, mp = cm.calculate_hp_mp(player.experience)
        atk = cm.calculate_atk(
            player.experience, player.atkpractice, 0,
            player.physical_damage, player.magic_damage, player.cultivation_type
        )
        lv = player.level_index
        wave_hp = int((400 + 200 * lv) * random.uniform(0.9, 1.4))
        wave_atk = int((50 + 40 * lv) * random.uniform(0.9, 1.3))
        wave = CombatStats(
            user_id="wave", name=f"{state['monster']}·浪潮兵",
            hp=wave_hp, max_hp=wave_hp, mp=0, max_mp=0,
            atk=wave_atk, defense=4 + 5 * lv, crit_rate=8,
        )
        p_stats = CombatStats(
            user_id=uid, name=player.user_name or "无名道友",
            hp=hp, max_hp=hp, mp=mp, max_mp=mp, atk=atk,
            exp=player.experience, element=cm.get_element_from_name(player.weapon),
        )
        result = cm.player_vs_boss(p_stats, wave)
        win = result.get("winner") == uid

        progress = await self.db.ext.syscfg_get_number(self.PROGRESS_KEY)
        target = int(state.get("target", 1))

        if not win:
            return True, (
                f"💔 你被浪潮妖兽击退了！\n"
                f"━━━━━━━━━━━━━━━\n"
                f"📊 全服镇压值：{progress:,} / {target:,}\n"
                f"💡 整备再战（/强化 /服丹），每日还有 {self.DAILY_HUNTS} 次机会"
            )

        damage = max(1, int(wave_hp * 1.2))
        new_progress = await self.db.ext.syscfg_adjust_number(self.PROGRESS_KEY, damage)
        my_total = await self.db.ext.syscfg_adjust_number(self._dmg_prefix(event_id) + uid, damage)
        remain = max(0, target - new_progress)

        lines = [
            f"⚔️【驰援巢穴】你击溃了{state['monster']}·浪潮兵！",
            "━━━━━━━━━━━━━━━",
            f"💥 镇压伤害：+{damage:,}",
            f"🧮 你的累计镇压：{my_total:,}",
            f"📊 全服镇压值：{new_progress:,} / {target:,}",
        ]
        if new_progress >= target:
            settle_msg = await self._settle(state, True)
            if settle_msg:
                lines.append(settle_msg)
                return True, "\n".join(lines)
        pct = min(100.0, new_progress * 100.0 / max(1, target))
        lines.append(f"⏳ 镇压进度：{pct:.1f}%（还差 {remain:,}）")
        return True, "\n".join(lines)

    async def get_status(self) -> str:
        state = await self.get_state()
        if not state:
            return "🌫 当前没有妖兽巢穴入侵。管理员可 /开启巢穴入侵。"
        expire_msg = await self._check_expire(state)
        if expire_msg:
            return expire_msg
        if state.get("settled") or state.get("open") is False:
            # v7.5：上一场已结算——只提示结束，绝不再洗劫
            return ("🌫 上一场【妖兽巢穴入侵】已结束并完成结算，当前没有进行中的入侵。\n"
                    "💡 管理员可 /开启巢穴入侵 开启新的一场。")
        state = await self.get_state() or state
        progress = await self.db.ext.syscfg_get_number(self.PROGRESS_KEY)
        target = int(state.get("target", 1))
        remain = max(0, int(state.get("end_ts", 0)) - int(time.time()))
        pct = min(100.0, progress * 100.0 / max(1, target))
        filled = int(pct // 5)
        bar = "█" * filled + "░" * (20 - filled)
        return (
            f"🐗【巢穴入侵·{state['monster']}】\n"
            "━━━━━━━━━━━━━━━\n"
            f"镇压值 [{bar}] {pct:.1f}%\n"
            f"📊 {progress:,} / {target:,}\n"
            f"⏳ 剩余：{remain // 60} 分 {remain % 60} 秒\n"
            "━━━━━━━━━━━━━━━\n"
            f"💡 /驰援巢穴 迎战浪潮妖兽（每日{self.DAILY_HUNTS}次）\n"
            f"💡 胜利伤害计入镇压值，达标全服有奖、失败全服洗劫！"
        )
