# handlers/pet_handlers.py
from ..compat.api.event import MessageEvent
from ..data import DataBase
from ..managers.pet_manager import PetManager
from ..models import Player
from .utils import player_required

class PetHandlers:
    def __init__(self, db: DataBase, pet_mgr: PetManager):
        self.db = db
        self.pet_mgr = pet_mgr

    @player_required
    async def handle_my_pet(self, player: Player, event: MessageEvent):
        pets = await self.pet_mgr.list_pets(player.user_id)
        pet = pets[0] if pets else None
        if not pet:
            yield event.plain_result("🐾 你当前没有携带任何灵兽。\n💡 发送「/孵化灵兽 <名字>」契约一只。")
            return

        pet_info = self.pet_mgr.PET_TYPES.get(pet["pet_type"], {"desc": "未知"})
        roster = []
        for i, p in enumerate(pets, 1):
            mark = " ⭐出战中" if p.get("active") else ""
            roster.append(f"  {i}. {p['pet_name']} Lv.{p['level']}"
                          f"（{p['exp']}/{p['level'] * 500}）{mark}")
        msg = (
            f"🐾 你的灵兽：{pet['pet_name']}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"等级：Lv.{pet['level']} ({pet['exp']}/{pet['level']*500})\n"
            f"特性：{pet_info['desc']}\n"
            f"协战概率：{int((0.2 + pet['level'] * 0.01) * 100)}%\n"
            f"━━━━━━━━━━━━━━━\n"
            f"🏠 灵兽栏：{len(pets)}/{self.pet_mgr.kennel_size}\n"
            + "\n".join(roster) +
            f"\n━━━━━━━━━━━━━━━\n"
            f"💡 /喂养灵兽 喂 1 次 · /一键喂养灵兽 直接喂到升级\n"
            f"💡 /灵兽换养 <名称|编号> 切换出战（进度各自保留）\n"
            f"💡 /灵兽转移等级 <源> <目标> 把等级搬过去（每日 {self.pet_mgr.daily_transfers} 次）"
        )

        # ===== 图片卡片：成功只发图，失败/关闭降级为纯文本 =====
        try:
            from ..utils.image_generator import render_card_async, card_enabled
            card_path = None
            if card_enabled("CARD_PET"):
                card_path = await render_card_async(
                    "pet",
                    f"灵兽 · {pet['pet_name']}",
                    pet_info.get("desc", ""),
                    sections=[
                        {"name": "状态", "rows": [
                            ("等级", f"Lv.{pet['level']}"),
                            ("经验", f"{pet['exp']}/{pet['level'] * 500}"),
                            ("协战概率", f"{int((0.2 + pet['level'] * 0.01) * 100)}%"),
                            ("类型", pet.get("pet_type", "未知")),
                            ("灵兽栏", f"{len(pets)}/{self.pet_mgr.kennel_size}"),
                        ]},
                        {"name": "灵兽名录", "lines": [
                            f"{i}. {p['pet_name']} Lv.{p['level']}"
                            f"{' ⭐出战' if p.get('active') else ''}"
                            for i, p in enumerate(pets, 1)
                        ]},
                    ],
                    footer="/喂养灵兽 提升等级 · 协战等级越高触发越频繁",
                )
            if card_path:
                yield event.image_result(card_path)
            else:
                yield event.plain_result(msg)
        except Exception:
            yield event.plain_result(msg)

    @player_required
    async def handle_adopt(self, player: Player, event: MessageEvent, pet_name: str = ""):
        if not pet_name:
            available = "\n".join([f"· {k}：{v['desc']}" for k, v in self.pet_mgr.PET_TYPES.items()])
            yield event.plain_result(f"请指定你要契约的灵兽名称（消耗10万灵石）：\n{available}")
            return
            
        success, msg = await self.pet_mgr.adopt_pet(player, pet_name)
        yield event.plain_result(msg)

    @player_required
    async def handle_feed(self, player: Player, event: MessageEvent):
        # 灵兽窝：洞天家具，喂养消耗-20%
        cost_mult = 1.0
        try:
            async with self.db.conn.execute(
                "SELECT furniture FROM blessed_lands WHERE user_id = ?", (player.user_id,)
            ) as cursor:
                row = await cursor.fetchone()
            if row and row[0] and "灵兽窝" in row[0]:
                cost_mult = 0.8
        except Exception:
            pass
        success, msg = await self.pet_mgr.feed_pet(player, cost_mult)
        if success and cost_mult < 1.0:
            msg += "\n🛋️ 灵兽窝生效：喂养消耗-20%"
        yield event.plain_result(msg)

    async def _pet_cost_mult(self, player) -> float:
        """灵兽窝家具：喂养消耗 -20%。"""
        try:
            async with self.db.conn.execute(
                "SELECT furniture FROM blessed_lands WHERE user_id = ?", (player.user_id,)
            ) as cursor:
                row = await cursor.fetchone()
            if row and row[0] and "灵兽窝" in row[0]:
                return 0.8
        except Exception:
            pass
        return 1.0

    @player_required
    async def handle_feed_all(self, player: Player, event: MessageEvent):
        """v7.4 一键喂养：直接喂到本级升满（升 1 级）"""
        cost_mult = await self._pet_cost_mult(player)
        success, msg = await self.pet_mgr.feed_pet_until_levelup(player, cost_mult)
        if success and cost_mult < 1.0:
            msg += "\n🛋️ 灵兽窝生效：喂养消耗-20%"
        yield event.plain_result(msg)

    @player_required
    async def handle_swap_pet(self, player: Player, event: MessageEvent, arg: str = ""):
        """v7.4 灵兽换养：切换出战灵兽（进度保留）"""
        success, msg = await self.pet_mgr.swap_pet(player, arg)
        prefix = "" if success else ""
        yield event.plain_result(f"{prefix}{msg}")

    @player_required
    async def handle_transfer_pet(self, player: Player, event: MessageEvent, arg: str = ""):
        """v7.4 灵兽等级转移：/灵兽转移等级 <源> <目标>"""
        parts = (arg or "").strip().split()
        if len(parts) < 2:
            yield event.plain_result(
                "用法：/灵兽转移等级 <源灵兽> <目标灵兽>\n"
                "例如：/灵兽转移等级 火灵狐 冰晶兽（把火灵狐的等级搬给冰晶兽，源灵兽归 Lv.1）\n"
                f"💡 每日 {self.pet_mgr.daily_transfers} 次；发 /我的灵兽 查看编号与名称")
            return
        success, msg = await self.pet_mgr.transfer_pet_level(player, parts[0], parts[1])
        yield event.plain_result(msg)

    @player_required
    async def handle_release(self, player: Player, event: MessageEvent):
        success, msg = await self.pet_mgr.release_pet(player)
        yield event.plain_result(msg)

    @player_required
    async def handle_devour(self, player: Player, event: MessageEvent):
        success, msg = await self.pet_mgr.devour_pet(player)
        yield event.plain_result(msg)