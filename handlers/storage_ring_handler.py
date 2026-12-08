# handlers/storage_ring_handler.py

from ..compat.api.event import MessageEvent
from ..compat.api import logger
from ..compat.api.all import At, Plain
from ..data import DataBase
from ..core import StorageRingManager
from ..config_manager import ConfigManager
from ..models import Player
from .utils import player_required, display_name

CMD_STORAGE_RING = "储物戒"
CMD_STORE_ITEM = "存入"
CMD_RETRIEVE_ITEM = "取出"
CMD_UPGRADE_RING = "更换储物戒"
CMD_DISCARD_ITEM = "丢弃"
CMD_GIFT_ITEM = "赠予"
CMD_ACCEPT_GIFT = "接收"
CMD_REJECT_GIFT = "拒绝"
CMD_STORE_ALL = "存入所有"
CMD_RETRIEVE_ALL = "取出所有"
CMD_SEARCH_ITEM = "搜索物品"
CMD_VIEW_CATEGORY = "查看分类"

# 物品分类定义
ITEM_CATEGORIES = {
    "材料": ["灵草", "精铁", "玄铁", "星辰石", "灵石碎片", "灵兽毛皮", "灵兽内丹", 
             "妖兽精血", "功法残页", "秘境精华", "天材地宝", "混沌精华", "神兽之骨", 
             "远古秘籍", "仙器碎片"],
    "装备": ["武器", "防具", "法器"],
    "功法": ["心法", "技能"],
    "其他": []
}

__all__ = ["StorageRingHandler"]


class StorageRingHandler:
    """储物戒系统处理器"""

    def __init__(self, db: DataBase, config_manager: ConfigManager):
        self.db = db
        self.config_manager = config_manager
        self.storage_ring_manager = StorageRingManager(db, config_manager)

    @player_required
    async def handle_storage_ring(self, player: Player, event: MessageEvent):
        """显示储物戒信息"""
        display_name = player.user_name or "无名道友"

        # 获取储物戒信息
        ring_info = self.storage_ring_manager.get_storage_ring_info(player)
        items = ring_info.get('items') or {}

        lines = [
            f"=== {display_name} 的储物戒 ===\n",
            f"【{ring_info['name']}】（{ring_info['rank']}）\n",
            f"{ring_info['description']}\n",
            f"\n空间：无限（已装 {len(items)} 种 / {sum(items.values())} 件）\n",
            "━━━━━━━━━━━━━━━\n",
        ]

        if items:
            categorized = self._categorize_items(items)
            for category, cat_items in categorized.items():
                if cat_items:
                    lines.append(f"【{category}】\n")
                    for item_name, count in cat_items:
                        if count > 1:
                            lines.append(f"  · {item_name}×{count}\n")
                        else:
                            lines.append(f"  · {item_name}\n")
        else:
            lines.append("【存储物品】空\n")

        # 空间警告
        warning = self.storage_ring_manager.get_space_warning(player)
        if warning:
            lines.append(f"\n{warning}\n")

        lines.append(f"\n{'=' * 28}\n")
        lines.append(f"取出：{CMD_RETRIEVE_ITEM} 物品名 [数量]\n")
        lines.append(f"搜索：{CMD_SEARCH_ITEM} 关键词\n")
        lines.append(f"升级：{CMD_UPGRADE_RING} 储物戒名")

        text_msg = "".join(lines)

        # ===== 图片卡片：成功只发图，失败/关闭降级为纯文本 =====
        try:
            from ..utils.image_generator import render_card_async, card_enabled
            card_path = None
            if card_enabled("CARD_BAG"):
                enchant = ring_info.get("enchant", 0)
                rows = []
                for item_name, count in list(items.items())[:14]:
                    rows.append((item_name[:12], f"x{count}"))
                if not rows:
                    rows.append(("空空如也", "—"))
                card_path = await render_card_async(
                    "bag",
                    f"{display_name} 的储物戒",
                    f"【{ring_info['name']}】({ring_info['rank']})",
                    sections=[
                        {"name": "容量", "rows": [
                            ("储物戒", ring_info["name"]),
                            ("空间", "无限（v6.20 起不再受格数限制）"),
                            ("已装入", f"{len(items)} 种 · {sum(items.values())} 件"),
                            ("空间附魔", f"+{enchant}" if enchant else "无（仅影响品阶展示）"),
                        ]},
                        {"name": "物品清单", "rows": rows},
                    ],
                    footer="共 {n} 种物品 · /取出 丹药名（丹药会进丹药背包）· /放入 放回".format(n=len(items)),
                )
            if card_path:
                yield event.image_result(card_path)
            else:
                yield event.plain_result(text_msg)
        except Exception:
            yield event.plain_result(text_msg)

    @player_required
    async def handle_store_item(self, player: Player, event: MessageEvent, args: str):
        """存入物品到储物戒 - 已禁用手动存入"""
        yield event.plain_result(
            "📦 储物戒说明：\n"
            "物品会在以下情况自动存入储物戒：\n"
            "  · 商店购买物品\n"
            "  · 历练/秘境获得物品\n"
            "  · Boss击杀掉落\n"
            "  · 悬赏任务奖励\n"
            "  · 卸下装备\n"
            "\n⚠️ 不支持手动存入物品"
        )

    def _is_pill(self, item_name: str) -> bool:
        """该物品是否属于"丹药"（能进丹药背包直接服用）。"""
        try:
            cm = self.config_manager
            if item_name in getattr(cm, "pills_data", {}):
                return True
            if item_name in getattr(cm, "exp_pills_data", {}):
                return True
            if item_name in getattr(cm, "utility_pills_data", {}):
                return True
            for cfg in (getattr(cm, "items_data", {}) or {}).values():
                if cfg.get("name") == item_name:
                    return cfg.get("type") == "丹药"
        except Exception:
            pass
        return False

    def _item_kind(self, item_name: str) -> str:
        """返回"武器 / 防具 / 心法 / 功法"等用于提示的类别，未知返回空串。"""
        try:
            cm = self.config_manager
            weapon = (getattr(cm, "weapons_data", {}) or {}).get(item_name)
            if weapon:
                sub = weapon.get("subtype") or weapon.get("type") or "武器"
                return "防具" if sub in ("防具", "armor") else "武器"
            for cfg in (getattr(cm, "items_data", {}) or {}).values():
                if cfg.get("name") == item_name:
                    sub = cfg.get("subtype") or cfg.get("type") or ""
                    if cfg.get("type") == "功法" or sub in ("心法", "功法", "technique"):
                        return "功法/心法"
                    if sub in ("武器", "法器") or cfg.get("type") == "法器":
                        return "武器"
                    if sub == "防具":
                        return "防具"
        except Exception:
            pass
        return ""

    @player_required
    async def handle_put_item(self, player: Player, event: MessageEvent, args: str):
        """放入：把丹药背包里的丹药（或身上已穿的装备）放回储物戒。"""
        if not args or not args.strip():
            yield event.plain_result(
                "📥 放入储物戒\n"
                "━━━━━━━━━━━━━━━\n"
                "用法：/放入 <物品名> [数量]\n"
                "  · 丹药 → 从丹药背包放回储物戒\n"
                "  · 已穿戴的武器/防具/心法 → 卸下并存入储物戒\n"
                "示例：/放入 炼气丹 5　/放入 乾坤伞"
            )
            return

        args = args.strip()
        parts = args.rsplit(" ", 1)
        if len(parts) == 2 and parts[1].isdigit():
            item_name, count = parts[0], int(parts[1])
        else:
            item_name, count = args, 1
        if count <= 0:
            yield event.plain_result("数量必须大于 0")
            return

        # 1) 已穿戴的装备 → 卸下存入
        equipped_slot = None
        if item_name and item_name in (player.weapon, player.armor, player.main_technique):
            equipped_slot = ("weapon" if item_name == player.weapon
                             else "armor" if item_name == player.armor else "main_technique")
            await self.db.update_player_fields(player.user_id, **{equipped_slot: ""})
            ok, _ = await self.storage_ring_manager.store_item(player, item_name, 1, silent=True)
            yield event.plain_result(
                f"📥 已把【{item_name}】从装备栏卸下并存入储物戒" if ok
                else f"❌ 卸下成功，但存入储物戒失败，请重试")
            return

        # 2) 丹药固定存放于丹药背包（v3.56.1：储物戒不再拒收丹药，统一进背包）
        if self._is_pill(item_name):
            yield event.plain_result(
                f"ℹ️【{item_name}】是丹药，固定存放在丹药背包里，不需要放入储物戒。\n"
                f"💡 直接 /服用丹药 {item_name} 即可；/丹药背包 可查看全部持有丹药")
            return

        inventory = player.get_pills_inventory()
        if item_name not in inventory or inventory[item_name] <= 0:
            yield event.plain_result(
                f"❌ 丹药背包里没有【{item_name}】\n"
                f"💡 /丹药背包 查看持有丹药；储物戒里的物品无需放入")
            return
        move = min(count, inventory[item_name])
        inventory[item_name] -= move
        if inventory[item_name] <= 0:
            inventory.pop(item_name, None)
        player.set_pills_inventory(inventory)
        await self.db.update_player_fields(player.user_id, pills_inventory=player.pills_inventory)
        ok, msg = await self.storage_ring_manager.store_item(player, item_name, move, silent=True)
        if not ok:
            # 存回背包，避免丢失
            inventory[item_name] = inventory.get(item_name, 0) + move
            player.set_pills_inventory(inventory)
            await self.db.update_player_fields(player.user_id, pills_inventory=player.pills_inventory)
            yield event.plain_result(f"❌ 放入失败：{msg or '储物戒异常'}，丹药已退回背包")
            return
        yield event.plain_result(
            f"📥 已把【{item_name}】x{move} 放入储物戒\n"
            f"💡 需要服用时再 /取出 {item_name} {move}")

    @player_required
    async def handle_retrieve_item(self, player: Player, event: MessageEvent, args: str):
        """从储物戒取出物品"""
        if not args or args.strip() == "":
            yield event.plain_result(
                f"请指定要取出的物品\n"
                f"用法：{CMD_RETRIEVE_ITEM} 物品名 [数量]\n"
                f"示例：{CMD_RETRIEVE_ITEM} 精铁 5"
            )
            return

        args = args.strip()
        parts = args.rsplit(" ", 1)

        # 解析物品名和数量
        if len(parts) == 2 and parts[1].isdigit():
            item_name = parts[0]
            count = int(parts[1])
        else:
            item_name = args
            count = 1

        if count <= 0:
            yield event.plain_result("数量必须大于0")
            return

        # ===== v3.56.1 修复：取出不再"凭空销毁" =====
        # 储物戒从 v6.20 起就是无限容量的背包，取出的东西原本无处可放 → 直接蒸发。
        # 现在按物品类型分流：
        #   · 丹药  → 移入丹药背包（可直接 /服用丹药）
        #   · 其它  → 原样留在储物戒，提示直接用 /装备、/赠予
        items = player.get_storage_ring_items()
        if item_name not in items:
            yield event.plain_result(f"❌ 储物戒中没有【{item_name}】")
            return
        if count > items[item_name]:
            yield event.plain_result(
                f"❌ 储物戒中【{item_name}】数量不足（当前 {items[item_name]} 个）")
            return

        if self._is_pill(item_name):
            inventory = player.get_pills_inventory()
            inventory[item_name] = inventory.get(item_name, 0) + count
            left = items[item_name] - count
            if left > 0:
                items[item_name] = left
            else:
                items.pop(item_name, None)
            player.set_pills_inventory(inventory)
            player.set_storage_ring_items(items)
            await self.db.update_player_fields(
                player.user_id,
                pills_inventory=player.pills_inventory,
                storage_ring_items=player.storage_ring_items)
            await self.db.conn.commit()
            yield event.plain_result(
                f"✅ 已把【{item_name}】x{count} 从储物戒移到丹药背包\n"
                f"━━━━━━━━━━━━━━━\n"
                f"💊 现在可以 /服用丹药 {item_name}\n"
                f"💡 也可以用 /放入 {item_name} 数量 放回储物戒"
            )
            return

        # 非丹药：储物戒本身就是背包，不做任何删除
        tip = ""
        kind = self._item_kind(item_name)
        if kind:
            tip = f"\n💡 这是{kind}，直接 /装备 {item_name} 即可穿戴"
        yield event.plain_result(
            f"ℹ️【{item_name}】已经在你的储物戒（也就是背包）里了，不需要取出。\n"
            f"━━━━━━━━━━━━━━━\n"
            f"🎒 储物戒自 v6.20 起为【无限空间】，物品随取随用：\n"
            f"  · 装备类 → /装备 {item_name}\n"
            f"  · 查看详情 → /物品信息 {item_name}\n"
            f"  · 送人 → /赠予 @道友 {item_name} 数量\n"
            f"  · 丹药 → 会自动进丹药背包，也可用 /放入 转存"
            f"{tip}"
        )
        return

        success, message = await self.storage_ring_manager.retrieve_item(player, item_name, count)

        if success:
            yield event.plain_result(f"✅ {message}")
        else:
            yield event.plain_result(f"❌ {message}")

    @player_required
    async def handle_discard_item(self, player: Player, event: MessageEvent, args: str):
        """丢弃储物戒中的物品"""
        if not args or args.strip() == "":
            yield event.plain_result(
                f"请指定要丢弃的物品\n"
                f"用法：{CMD_DISCARD_ITEM} 物品名 [数量]\n"
                f"示例：{CMD_DISCARD_ITEM} 精铁 5\n"
                f"⚠️ 丢弃的物品将永久销毁！"
            )
            return

        args = args.strip()
        parts = args.rsplit(" ", 1)

        # 解析物品名和数量
        if len(parts) == 2 and parts[1].isdigit():
            item_name = parts[0]
            count = int(parts[1])
        else:
            item_name = args
            count = 1

        if count <= 0:
            yield event.plain_result("数量必须大于0")
            return

        # 丢弃物品
        success, message = await self.storage_ring_manager.discard_item(player, item_name, count)

        if success:
            yield event.plain_result(f"🗑️ {message}")
        else:
            yield event.plain_result(f"❌ {message}")

    @player_required
    async def handle_gift_item(self, player: Player, event: MessageEvent, args: str):
        """赠予物品给其他玩家"""
        target_id = None
        item_name = None
        count = 1

        # 从消息链中提取 At 组件和 Plain 文本
        text_parts = []
        message_chain = event.message_obj.message if hasattr(event, 'message_obj') and event.message_obj else []
        
        for comp in message_chain:
            if isinstance(comp, Plain):
                text_parts.append(comp.text)

        # 目标解析优先走框架 mentions（@某人，其 id 是 openid 而非纯数字）
        from .utils import resolve_target_id

        target_id = await resolve_target_id(self.db, event, "")

        # 合并文本内容并移除命令前缀
        text_content = "".join(text_parts).strip()
        for prefix in ["#赠予", "/赠予", "赠予"]:
            if text_content.startswith(prefix):
                text_content = text_content[len(prefix):].strip()
                break
        
        # 如果没有从At组件获取到target_id，尝试从文本解析纯数字QQ号
        if not target_id and text_content:
            parts = text_content.split(None, 1)
            if len(parts) >= 1:
                potential_id = parts[0].lstrip('@')
                if potential_id.isdigit() and len(potential_id) >= 5:
                    target_id = potential_id
                    text_content = parts[1].strip() if len(parts) > 1 else ""

        # 解析物品名和数量
        if text_content:
            parts = text_content.rsplit(" ", 1)
            if len(parts) == 2 and parts[1].isdigit():
                item_name = parts[0].strip()
                count = int(parts[1])
            else:
                item_name = text_content.strip()

        # 验证必要参数
        if not target_id:
            yield event.plain_result(
                f"请指定赠予对象\n"
                f"用法：{CMD_GIFT_ITEM} @某人 物品名 [数量]\n"
                f"或：{CMD_GIFT_ITEM} QQ号 物品名 [数量]\n"
                f"示例：{CMD_GIFT_ITEM} 123456789 精铁 5"
            )
            return

        if not item_name:
            yield event.plain_result("请指定要赠予的物品名称")
            return

        if count <= 0:
            yield event.plain_result("数量必须大于0")
            return

        # 检查持有：储物戒优先；丹药则在丹药背包里（v3.56.2 起丹药固定存背包）
        in_ring = self.storage_ring_manager.has_item(player, item_name, count)
        pill_stock = 0
        if not in_ring and self._is_pill(item_name):
            pill_stock = int(player.get_pills_inventory().get(item_name, 0))
            if pill_stock < count:
                if pill_stock == 0:
                    yield event.plain_result(
                        f"❌ 你的丹药背包和储物戒里都没有【{item_name}】\n"
                        f"💡 /丹药背包 查看持有丹药")
                else:
                    yield event.plain_result(
                        f"❌ 丹药背包中【{item_name}】数量不足（当前 {pill_stock} 个）")
                return
        elif not in_ring:
            current = self.storage_ring_manager.get_item_count(player, item_name)
            if current == 0:
                yield event.plain_result(
                    f"❌ 储物戒中没有【{item_name}】\n"
                    f"💡 丹药在 /丹药背包 里；其它物品用 /搜索物品 关键词 查找")
            else:
                yield event.plain_result(f"储物戒中【{item_name}】数量不足（当前：{current}个）")
            return

        target_player = await self.db.get_player_by_id(target_id)
        if not target_player:
            yield event.plain_result("❌ 对方尚未开始修仙，无法接收赠予。")
            return

        if target_id == player.user_id:
            yield event.plain_result("不能赠予物品给自己")
            return

        # v3.52.8 修复(两步蒸发窗口)：扣物与建赠予单原子化——原实现 retrieve_item
        # 独立提交后，若建单前异常/崩溃，物品已扣但无赠予记录，永久蒸发。
        await self.db.begin_immediate()
        try:
            # 事务内重取最新数据（装饰器快照可能过期，整包写回会覆盖并发变更）
            fresh = await self.db.get_player_by_id(player.user_id)
            if fresh:
                player = fresh
            if in_ring:
                success, _ = await self.storage_ring_manager.retrieve_item(
                    player, item_name, count, external_transaction=True)
                if not success:
                    await self.db.conn.rollback()
                    yield event.plain_result("赠予失败：无法取出物品")
                    return
            else:
                # 丹药：从丹药背包扣除并落库（与建单同一事务）
                inventory = player.get_pills_inventory()
                if inventory.get(item_name, 0) < count:
                    await self.db.conn.rollback()
                    yield event.plain_result(f"❌ 丹药背包中【{item_name}】数量不足")
                    return
                inventory[item_name] -= count
                if inventory[item_name] <= 0:
                    inventory.pop(item_name, None)
                player.set_pills_inventory(inventory)
                await self.db.update_player_fields(
                    player.user_id, pills_inventory=player.pills_inventory, commit=False)

            # 存储待处理的赠予请求到数据库（commit=False：与扣物同事务）
            sender_name = player.user_name or "无名道友"
            await self.db.ext.create_pending_gift(
                receiver_id=target_id,
                sender_id=player.user_id,
                sender_name=sender_name,
                item_name=item_name,
                count=count,
                expires_hours=24,  # 24小时后过期
                commit=False,
            )
            await self.db.conn.commit()
        except Exception:
            await self.db.conn.rollback()
            raise

        target_name = await display_name(self.db, target_id)
        yield event.plain_result(
            f"📦 赠予请求已发送！\n"
            f"【{item_name}】x{count} → {target_name}\n"
            f"等待对方确认...（24小时内有效）\n"
            f"对方可使用 {CMD_ACCEPT_GIFT} 接收或 {CMD_REJECT_GIFT} 拒绝"
        )

    @player_required
    async def handle_accept_gift(self, player: Player, event: MessageEvent):
        """接收赠予的物品（带事务防并发）"""
        user_id = player.user_id

        # v3.25.5 修复：过期清理必须放在 BEGIN 之前（其内部 commit 会击穿外层事务，
        # 之后 DELETE 立即生效而 rollback 失效——store_item 失败时赠予物品蒸发）
        await self.db.ext.cleanup_expired_gifts()

        await self.db.begin_immediate()
        try:
            # 事务内重新获取请求（cleanup=False：清理已在事务外完成）
            gift = await self.db.ext.get_pending_gift(user_id, cleanup=False)
            if not gift:
                await self.db.conn.rollback()
                yield event.plain_result("你没有待接收的赠予物品")
                return

            item_name = gift["item_name"]
            count = gift["count"]
            sender_name = gift["sender_name"]
            gift_id = gift["id"]

            # 先删除请求记录，防止并发卡出多份
            cursor = await self.db.conn.execute("DELETE FROM pending_gifts WHERE id = ?", (gift_id,))
            if cursor.rowcount != 1:
                # 并发接收/拒绝下只有抢占到行的一方继续（v3.52.7：防物品复制）
                await self.db.conn.rollback()
                yield event.plain_result("该赠予请求已被处理")
                return

            # v3.52.7：事务内重取最新玩家数据——装饰器快照可能过期，
            # 旧快照整包写回会覆盖并发期间的其他背包变更
            player = await self.db.get_player_by_id(user_id) or player

            # 尝试存入
            success, message = await self.storage_ring_manager.store_item(player, item_name, count, external_transaction=True, silent=True)

            if success:
                # store_item(external_transaction=True) 只改内存，必须在事务内落库，否则物品只存在到下次重启
                await self.db.update_player_fields(
                    player.user_id,
                    storage_ring_items=player.storage_ring_items,
                    pills_inventory=player.pills_inventory,   # 丹药会进丹药背包，必须一起落库
                    commit=False
                )
                await self.db.conn.commit()
                is_pill = self._is_pill(item_name)
                yield event.plain_result(
                    f"✅ 已接收来自【{sender_name}】的赠予！\n"
                    f"获得：【{item_name}】x{count}" +
                    (f"\n💊 已存入丹药背包，可直接 /服用丹药 {item_name}" if is_pill else "")
                )
            else:
                # 存入失败，回滚事务（这样 pending_gift 不会被删，物品还在）
                await self.db.conn.rollback()
                yield event.plain_result(f"❌ 接收失败：{message}\n请清理储物戒空间后再接收。")
                
        except Exception as e:
            await self.db.conn.rollback()
            logger.error(f"接收赠予异常: {e}")
            yield event.plain_result("❌ 接收异常，请稍后再试。")

    @player_required
    async def handle_reject_gift(self, player: Player, event: MessageEvent):
        """拒绝赠予的物品

        v3.52.7 修复(物品复制)：与接收相同的"先占行后返还"事务模式。
        原实现无事务无占行：读 gift → 返还 sender（独立提交）→ 删行，
        与 /接收 并发时同一赠予双方到账；返还后删行前崩溃则物品复制。
        """
        user_id = player.user_id

        # 过期清理放在 BEGIN 之前（内部 commit 会击穿外层事务）
        await self.db.ext.cleanup_expired_gifts()

        await self.db.begin_immediate()
        try:
            gift = await self.db.ext.get_pending_gift(user_id, cleanup=False)
            if not gift:
                await self.db.conn.rollback()
                yield event.plain_result("你没有待处理的赠予请求")
                return

            item_name = gift["item_name"]
            count = gift["count"]
            sender_id = gift["sender_id"]
            sender_name = gift["sender_name"]
            gift_id = gift["id"]

            # 先占行：并发接收/拒绝只有 rowcount=1 的一方继续
            cursor = await self.db.conn.execute("DELETE FROM pending_gifts WHERE id = ?", (gift_id,))
            if cursor.rowcount != 1:
                await self.db.conn.rollback()
                yield event.plain_result("该赠予请求已被处理")
                return

            sender_player = await self.db.get_player_by_id(sender_id)
            if sender_player:
                # 返还物品：挂在外层事务统一提交，失败即整体回滚（赠予仍在，可重试）
                ok, message = await self.storage_ring_manager.store_item(
                    sender_player, item_name, count, external_transaction=True, silent=True)
                if not ok:
                    await self.db.conn.rollback()
                    yield event.plain_result(f"❌ 返还失败：{message}\n请稍后再试")
                    return
                await self.db.update_player_fields(
                    sender_player.user_id,
                    storage_ring_items=sender_player.storage_ring_items,
                    pills_inventory=sender_player.pills_inventory,   # 丹药返还进背包
                    commit=False
                )
            # 发送者已注销时物品随赠予销毁（与原实现语义一致）

            await self.db.conn.commit()
            yield event.plain_result(
                f"已拒绝来自【{sender_name}】的赠予\n"
                f"【{item_name}】x{count} 已返还"
            )
        except Exception as e:
            await self.db.conn.rollback()
            logger.error(f"拒绝赠予异常: {e}")
            yield event.plain_result("❌ 拒绝异常，请稍后再试。")

    @player_required
    async def handle_upgrade_ring(self, player: Player, event: MessageEvent, ring_name: str):
        """升级/更换储物戒"""
        if not ring_name or ring_name.strip() == "":
            # 显示可用的储物戒列表
            rings = self.storage_ring_manager.get_all_storage_rings()
            current_capacity = self.storage_ring_manager.get_ring_capacity(player.storage_ring)

            lines = [
                "=== 储物戒列表 ===\n",
                f"当前：【{player.storage_ring}】({current_capacity}格)\n",
                "━━━━━━━━━━━━━━━\n",
            ]

            for ring in rings:
                # 标记当前装备
                if ring["name"] == player.storage_ring:
                    marker = "✓ "
                elif ring["capacity"] <= current_capacity:
                    marker = "✗ "  # 容量不高于当前的
                else:
                    marker = "  "

                level_name = self.storage_ring_manager._format_required_level(ring["required_level_index"])
                lines.append(
                    f"{marker}【{ring['name']}】({ring['rank']})\n"
                    f"    容量：{ring['capacity']}格 | 需求：{level_name}\n"
                )

            lines.append(f"\n用法：{CMD_UPGRADE_RING} 储物戒名")
            lines.append("\n注：储物戒只能升级，不能卸下")

            yield event.plain_result("".join(lines))
            return

        ring_name = ring_name.strip()

        # 检查是否为储物戒类型
        ring_config = self.storage_ring_manager.get_storage_ring_config(ring_name)
        if not ring_config:
            yield event.plain_result(f"未找到储物戒：{ring_name}")
            return

        # 升级储物戒
        success, message = await self.storage_ring_manager.upgrade_ring(player, ring_name)

        if success:
            yield event.plain_result(f"✅ {message}")
        else:
            yield event.plain_result(f"❌ {message}")

    def _categorize_items(self, items: dict) -> dict:
        """将物品按分类整理"""
        result = {cat: [] for cat in ITEM_CATEGORIES.keys()}
        
        for item_name, count in items.items():
            categorized = False
            for category, keywords in ITEM_CATEGORIES.items():
                if category == "其他":
                    continue
                # 检查物品名是否包含分类关键词
                for keyword in keywords:
                    if keyword in item_name or item_name in keyword:
                        result[category].append((item_name, count))
                        categorized = True
                        break
                if categorized:
                    break
            
            # 根据配置判断物品类型
            if not categorized:
                item_config = self.config_manager.items_data.get(item_name, {})
                item_type = item_config.get("type", "")
                
                if item_type in ["weapon", "武器"]:
                    result["装备"].append((item_name, count))
                elif item_type in ["armor", "防具"]:
                    result["装备"].append((item_name, count))
                elif item_type in ["technique", "功法", "main_technique"]:
                    result["功法"].append((item_name, count))
                elif item_type in ["material", "材料"]:
                    result["材料"].append((item_name, count))
                else:
                    result["其他"].append((item_name, count))
        
        # 移除空分类
        return {k: v for k, v in result.items() if v}

    @player_required
    async def handle_search_item(self, player: Player, event: MessageEvent, keyword: str):
        """搜索储物戒中的物品"""
        if not keyword or keyword.strip() == "":
            yield event.plain_result(
                f"请指定搜索关键词\n"
                f"用法：{CMD_SEARCH_ITEM} 关键词\n"
                f"示例：{CMD_SEARCH_ITEM} 灵草"
            )
            return

        keyword = keyword.strip().lower()
        items = player.get_storage_ring_items()
        
        # 模糊搜索
        matched = []
        for item_name, count in items.items():
            if keyword in item_name.lower():
                matched.append((item_name, count))
        
        if not matched:
            yield event.plain_result(f"未找到包含「{keyword}」的物品")
            return
        
        lines = [f"=== 搜索结果：{keyword} ===\n"]
        for item_name, count in matched:
            lines.append(f"  · {item_name}×{count}\n")
        lines.append(f"\n共找到 {len(matched)} 种物品")
        
        yield event.plain_result("".join(lines))

    @player_required
    async def handle_store_all(self, player: Player, event: MessageEvent, category: str = None):
        """批量存入物品（预留接口，实际物品来源需要其他系统配合）"""
        yield event.plain_result(
            "📦 批量存入功能说明：\n"
            "当前物品会在以下情况自动存入储物戒：\n"
            "  · 商店购买物品\n"
            "  · 历练/秘境获得物品\n"
            "  · Boss击杀掉落\n"
            "  · 悬赏任务奖励\n"
            "  · 卸下装备\n"
            "\n所有物品获取后会自动存入储物戒"
        )

    @player_required
    async def handle_retrieve_all(self, player: Player, event: MessageEvent, category: str = None):
        """批量取出指定分类的物品"""
        if not category or category.strip() == "":
            yield event.plain_result(
                f"请指定要取出的分类\n"
                f"用法：{CMD_RETRIEVE_ALL} 分类名\n"
                f"可用分类：材料、装备、功法、其他\n"
                f"示例：{CMD_RETRIEVE_ALL} 材料"
            )
            return
        
        category = category.strip()
        if category not in ITEM_CATEGORIES:
            yield event.plain_result(f"未知分类：{category}\n可用分类：材料、装备、功法、其他")
            return
        
        items = player.get_storage_ring_items()
        categorized = self._categorize_items(items)
        cat_items = categorized.get(category, [])
        
        if not cat_items:
            yield event.plain_result(f"储物戒中没有【{category}】类物品")
            return
        
        # 取出所有该分类的物品
        retrieved = []
        failed = []
        for item_name, count in cat_items:
            success, msg = await self.storage_ring_manager.retrieve_item(player, item_name, count)
            if success:
                retrieved.append(f"{item_name}×{count}")
            else:
                failed.append(f"{item_name}：{msg}")
        
        lines = [f"=== 批量取出【{category}】 ===\n"]
        if retrieved:
            lines.append("✅ 已取出：\n")
            for item in retrieved:
                lines.append(f"  · {item}\n")
        if failed:
            lines.append("\n❌ 失败：\n")
            for item in failed:
                lines.append(f"  · {item}\n")
        
        yield event.plain_result("".join(lines))
