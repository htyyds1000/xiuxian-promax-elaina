# handlers/nickname_handler.py
"""道号系统处理器 —— 道号即玩家全服唯一显示名（创建角色时必填，此处用于改名）

规则：
- 2-12 个字符，只能中文/英文/数字/下划线，全服唯一
- 改名花费 100 灵石
- 改名冷却 7 天
"""
import time

from ..compat.api.event import MessageEvent
from ..data import DataBase
from ..models import Player
from .utils import RENAME_COOLDOWN, RENAME_COST, player_required, validate_dao_name

__all__ = ["NicknameHandler"]


def _fmt_remaining(seconds: int) -> str:
    """把剩余秒数格式化成「X 天 Y 小时」/「Y 小时 Z 分」"""
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days} 天 {hours} 小时"
    if hours:
        return f"{hours} 小时 {minutes} 分"
    return f"{minutes} 分"


class NicknameHandler:
    """道号系统处理器"""

    def __init__(self, db: DataBase):
        self.db = db

    @staticmethod
    def _cd_key(user_id: str) -> str:
        return f"rename_ts_{user_id}"

    async def _last_rename_ts(self, user_id: str) -> int:
        try:
            raw = await self.db.ext.get_system_config(self._cd_key(user_id))
            return int(raw) if raw and str(raw).isdigit() else 0
        except Exception:
            return 0

    async def _set_rename_ts(self, user_id: str, ts: int) -> None:
        try:
            await self.db.ext.set_system_config(self._cd_key(user_id), str(int(ts)))
        except Exception:
            pass

    @player_required
    async def handle_change_nickname(self, player: Player, event: MessageEvent, new_name: str = ""):
        """改道号：100 灵石 / 7 天冷却"""
        current = (player.user_name or "").strip() or "无名道友"
        now = int(time.time())
        last_ts = await self._last_rename_ts(player.user_id)
        remain = (last_ts + RENAME_COOLDOWN) - now if last_ts else 0

        # 不带参数：展示道号面板
        if not new_name or not new_name.strip():
            lines = [
                "📛【道号】",
                "━━━━━━━━━━━━━━━",
                f"当前道号：{current}",
                f"改名花费：{RENAME_COST} 灵石",
                "改名冷却：7 天（一人一周一次）",
            ]
            if remain > 0:
                lines.append(f"⏳ 下次可改：还需 {_fmt_remaining(remain)}")
            else:
                lines.append("✅ 现在可以改名")
            lines += [
                "━━━━━━━━━━━━━━━",
                "💡 用法：/改道号 <新道号>",
                "💡 规则：2-12 字，中文/英文/数字/下划线，全服唯一",
            ]
            yield event.plain_result("\n".join(lines))
            return

        new_name = new_name.strip()
        ok, err = validate_dao_name(new_name)
        if not ok:
            yield event.plain_result(err + "\n示例：/改道号 云兮")
            return

        if new_name == current:
            yield event.plain_result("❌ 新道号与当前道号相同，无需修改。")
            return

        existing = await self.db.get_player_by_name(new_name)
        if existing and existing.user_id != player.user_id:
            yield event.plain_result(
                f"❌ 道号『{new_name}』已被其他修士使用。\n"
                f"💡 换一个试试，或加个前后缀区分（如：{new_name}真君）"
            )
            return

        if remain > 0:
            yield event.plain_result(
                "⏳【改名冷却中】\n"
                "━━━━━━━━━━━━━━━\n"
                "道号一改，天道有记，不可频繁更易。\n"
                f"⌛ 还需等待：{_fmt_remaining(remain)}\n"
                "━━━━━━━━━━━━━━━\n"
                f"💡 当前道号：{current}"
            )
            return

        if int(player.gold or 0) < RENAME_COST:
            yield event.plain_result(
                f"❌ 灵石不足，改道号需要 {RENAME_COST} 灵石（你有 {int(player.gold or 0):,}）。\n"
                "💡 去 /签到 或 /出关 攒一点吧。"
            )
            return

        # 先扣费再改名；改名写库失败则退费
        try:
            await self.db.add_player_gold(player.user_id, -RENAME_COST)
        except Exception:
            yield event.plain_result("❌ 扣除灵石失败，请稍后再试。")
            return

        try:
            await self.db.update_player_fields(player.user_id, user_name=new_name)
        except Exception:
            try:
                await self.db.add_player_gold(player.user_id, RENAME_COST)
            except Exception:
                pass
            yield event.plain_result("❌ 改名写入失败，灵石已退回。")
            return

        await self._set_rename_ts(player.user_id, now)
        player.user_name = new_name
        player.gold = max(0, int(player.gold or 0) - RENAME_COST)

        yield event.plain_result(
            "✅【改名成功】\n"
            "━━━━━━━━━━━━━━━\n"
            f"旧道号：{current}\n"
            f"新道号：{new_name}\n"
            f"花费：{RENAME_COST} 灵石\n"
            "下次可改：7 天后\n"
            "━━━━━━━━━━━━━━━\n"
            "从此仙途之上，便是此名。"
        )
