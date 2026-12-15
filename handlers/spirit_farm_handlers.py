# handlers/spirit_farm_handlers.py
"""灵田处理器"""
from ..compat.api.event import MessageEvent
from ..data import DataBase
from ..managers.spirit_farm_manager import SpiritFarmManager
from ..models import Player
from .utils import player_required

__all__ = ["SpiritFarmHandlers"]


class SpiritFarmHandlers:
    """灵田处理器"""
    
    def __init__(self, db: DataBase, farm_mgr: SpiritFarmManager):
        self.db = db
        self.mgr = farm_mgr
        self.last_harvest_ok = {}  # user_id -> bool，收获是否真正成功
    
    @player_required
    async def handle_farm_info(self, player: Player, event: MessageEvent):
        """查看灵田信息"""
        info = await self.mgr.get_farm_info(player.user_id)

        # ===== 图片卡片：成功只发图，失败/关闭降级为纯文本 =====
        try:
            from ..utils.image_generator import render_card_async, card_enabled
            card_path = None
            if card_enabled("CARD_FARM"):
                from ..managers.spirit_farm_manager import FARM_LEVELS
                import time as _time
                farm = await self.mgr.get_user_farm(player.user_id)
                if farm:
                    level_config = FARM_LEVELS.get(farm["level"], FARM_LEVELS[1])
                    now = int(_time.time())
                    rows = []
                    for i, crop in enumerate(farm["crops"][:8], 1):
                        remaining = max(0, crop["mature_time"] - now)
                        if remaining > 0:
                            status = f"还需{remaining // 3600}时{(remaining % 3600) // 60}分"
                        else:
                            status = "✅已成熟"
                        rows.append((f"{i}. {crop['name']}", status))
                    if not rows:
                        rows.append(("（空地）", "可种植"))
                    season_rows = []
                    if hasattr(self.mgr, "get_current_season"):
                        season_rows.append(("当前季节", f"{self.mgr.get_current_season()['icon']} {self.mgr.get_current_season()['name']}"))
                    card_path = await render_card_async(
                        "spirit",
                        f"我的灵田 Lv.{farm['level']}",
                        f"{player.user_name or '道友'} 的灵草园",
                        sections=[
                            {"name": "灵田", "rows": [
                                ("种植格数", f"{len(farm['crops'])}/{level_config['slots']}"),
                                ("土壤肥力", f"{farm.get('fertility', 100)}/100"),
                            ] + season_rows},
                            {"name": "种植中", "rows": rows},
                        ],
                        footer="/种植 <灵草名> · /收获 · /施肥 恢复肥力",
                    )
            if card_path:
                yield event.image_result(card_path)
            else:
                yield event.plain_result(info)
        except Exception:
            yield event.plain_result(info)
    
    @player_required
    async def handle_create_farm(self, player: Player, event: MessageEvent):
        """开垦灵田"""
        success, msg = await self.mgr.create_farm(player)
        yield event.plain_result(msg)
    
    @player_required
    async def handle_plant(self, player: Player, event: MessageEvent, herb_name: str = ""):
        """种植灵草"""
        if not herb_name.strip():
            herbs = getattr(self.mgr, "herbs", {}) or {}
            rows = self.mgr.list_seeds() if hasattr(self.mgr, "list_seeds") else []
            by_rank = {}
            for r in rows:
                by_rank.setdefault(r["rank"], []).append(r)
            lines = [f"🌱 可种植清单（共 {len(herbs)} 种，各种材料都能种）", "━━━━━━━━━━━━━━━"]
            for rk in ("黄阶", "玄阶", "地阶", "天阶"):
                items = by_rank.get(rk) or []
                if not items:
                    continue
                sample = "、".join(x["name"] for x in items[:6])
                lines.append(f"【{rk}】{len(items)} 种 · 例：{sample}")
            lines.append("━━━━━━━━━━━━━━━")
            lines.append("💡 /种植 <材料名> [数量] 下种（种子＝材料本体，从储物戒扣）")
            lines.append("💡 没有种子？/种子商店 【品阶】 或 /买种子 <材料名> <数量>")
            yield event.plain_result("\n".join(lines))
            return
        
        # 解析数量后缀
        import re
        # 支持两种格式：灵草6 或 灵草 6
        match = re.match(r"(.*?)(\d+)$", herb_name.strip())
        if match:
            name = match.group(1).strip()
            count = int(match.group(2))
            count = max(1, count)  # 至少种植1株
        else:
            # 检查是否有空格分隔的数量
            parts = herb_name.strip().split()
            if len(parts) == 2 and parts[1].isdigit():
                name = parts[0].strip()
                count = int(parts[1])
                count = max(1, count)
            else:
                name = herb_name.strip()
                count = 1
        
        success, msg = await self.mgr.plant_herb(player, name, count)
        yield event.plain_result(msg)
    
    @player_required
    async def handle_harvest(self, player: Player, event: MessageEvent):
        """收获灵草"""
        success, msg = await self.mgr.harvest(player)
        self.last_harvest_ok[player.user_id] = bool(success)  # 供任务进度判定（按用户隔离）
        yield event.plain_result(msg)
    
    @player_required
    async def handle_upgrade_farm(self, player: Player, event: MessageEvent):
        """升级灵田"""
        success, msg = await self.mgr.upgrade_farm(player)
        yield event.plain_result(msg)

    # ===== v7.4 种子商店 =====

    @player_required
    async def handle_seed_shop(self, player: Player, event: MessageEvent, arg: str = ""):
        """/种子商店 [品阶|关键词]"""
        arg = (arg or "").strip()
        rows = self.mgr.list_seeds(rank=arg)
        if not rows and arg:
            rows = self.mgr.list_seeds(keyword=arg)
        if not rows:
            yield event.plain_result(f"❌ 没有找到与【{arg}】匹配的种子。发 /种子商店 看全部品阶。")
            return
        lines = [f"🌰【种子商店】{('· ' + arg) if arg else '· 全部品阶'}", "━━━━━━━━━━━━━━━"]
        for r in rows[:24]:
            lines.append(
                f"{r['name']}（{r['rank']}）{r['price']:,} 灵石/颗 · "
                f"{r['grow_minutes']} 分钟熟 · 修为+{r['exp_yield']:,}"
            )
        if len(rows) > 24:
            lines.append(f"…共 {len(rows)} 种，用 /种子商店 黄阶|玄阶|地阶|天阶 或 /种子商店 <关键词> 缩小范围")
        lines.append("━━━━━━━━━━━━━━━")
        lines.append("💡 /买种子 <材料名> <数量>（种子＝材料本体，买完直接 /种植）")
        yield event.plain_result("\n".join(lines))

    @player_required
    async def handle_buy_seed(self, player: Player, event: MessageEvent, arg: str = ""):
        """/买种子 <材料名> [数量]"""
        arg = (arg or "").strip()
        if not arg:
            yield event.plain_result("用法：/买种子 <材料名> [数量]，例如 /买种子 万古铁 3\n💡 /种子商店 查看可买种子")
            return
        import re
        match = re.match(r"(.*?)(\d+)$", arg)
        if match:
            name = match.group(1).strip()
            count = max(1, int(match.group(2)))
        else:
            parts = arg.split()
            if len(parts) == 2 and parts[1].isdigit():
                name = parts[0].strip()
                count = max(1, int(parts[1]))
            else:
                name = arg
                count = 1
        success, msg = await self.mgr.buy_seed(player, name, count)
        yield event.plain_result(msg)
