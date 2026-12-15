# handlers/utils.py
# 通用工具函数和装饰器

import time
from functools import wraps
from typing import Callable, Coroutine, AsyncGenerator

from ..compat.api.event import MessageEvent
from ..models import Player
from ..models_extended import UserStatus

import re

# ===== 道号（玩家显示名）规则 =====
DAO_NAME_MIN = 2
DAO_NAME_MAX = 12
DAO_NAME_PATTERN = re.compile(r'^[\u4e00-\u9fa5a-zA-Z0-9_]+$')
RENAME_COST = 100           # 改道号花费（灵石）
RENAME_COOLDOWN = 7 * 86400  # 改道号冷却（秒）＝ 7 天


def validate_dao_name(name: str):
    """校验道号合法性。返回 (是否合法, 提示语)。"""
    name = (name or "").strip()
    if not name:
        return False, "道号不能为空。"
    if len(name) < DAO_NAME_MIN or len(name) > DAO_NAME_MAX:
        return False, f"❌ 道号长度需在 {DAO_NAME_MIN}-{DAO_NAME_MAX} 个字符之间（当前 {len(name)} 字）。"
    if not DAO_NAME_PATTERN.match(name):
        return False, "❌ 道号只能包含中文、英文、数字和下划线，不能有空格或特殊符号。"
    return True, ""


async def display_name(db, user_id, default: str = "无名道友") -> str:
    """把 user_id 解析成玩家道号，用于所有面向玩家的展示。

    没有角色 / 没设道号时返回 default —— 界面上一律显示名字，不再暴露 QQ 号或 openid。
    """
    try:
        player = await db.get_player_by_id(str(user_id))
        if player:
            name = (getattr(player, "user_name", "") or "").strip()
            if name:
                return name
    except Exception:
        pass
    return default


# ===== @ 提及（ElainaBot mentions）解析 =====
# 框架 core/message/parsers/group.py 里 event.mentions 是 **dict 列表**：
#   {"id": ..., "member_openid": ..., "member_nickname": ..., "is_you": bool, "bot": bool, "scope": "single|all"}
# 且 openid 不是纯数字（形如 8A1B2C3D...，可能带 - _），旧实现用 getattr + isdigit 判定，
# 导致「决斗 @某人」永远识别不到对手。这里统一按框架真实结构解析。
_AT_MARK_RE = re.compile(r"<@!?[^>\s]{1,120}>")
_MENTION_ID_KEYS = ("member_openid", "user_openid", "id", "member_id", "uin")


def strip_at_markers(text: str) -> str:
    """去掉消息里的 <@!openid> 标记。

    框架的 sanitize_content 用的正则是 <@!?[A-Za-z0-9]+>，openid 含 ``-``/``_`` 时会漏，
    残留的标记会让「^/指令」锚定匹配失败（表现为指令毫无反应）。
    """
    return _AT_MARK_RE.sub("", text or "").strip()


def _mention_field(mention, key):
    if isinstance(mention, dict):
        return mention.get(key)
    return getattr(mention, key, None)


def mention_users(event, exclude_ids=()) -> list:
    """把框架的 mentions 归一化成 [{"id","name","bot"}]，自动跳过 @机器人自己 与 @全体。"""
    try:
        raw = event.get_mentions() if hasattr(event, "get_mentions") else getattr(event, "mentions", None)
    except Exception:
        raw = None
    if not isinstance(raw, list):
        return []
    exclude = {str(x) for x in exclude_ids if x}
    out, seen = [], set()
    for mention in raw:
        if _mention_field(mention, "is_you") is True:
            continue                      # @的是机器人自己
        if str(_mention_field(mention, "scope") or "") == "all":
            continue                      # @全体成员
        uid = ""
        for key in _MENTION_ID_KEYS:
            value = _mention_field(mention, key)
            if value:
                uid = str(value)
                break
        if not uid or uid in exclude or uid in seen:
            continue
        seen.add(uid)
        name = ""
        for key in ("member_nickname", "nickname", "username"):
            value = _mention_field(mention, key)
            if value:
                name = str(value)
                break
        out.append({"id": uid, "name": name, "bot": bool(_mention_field(mention, "bot"))})
    return out


async def caller_name(db, event, default: str = "道友") -> str:
    """取「发指令的玩家」的道号 —— 全服身份一律用玩家自己取的名字。

    不再回落到 QQ 昵称/openid：没有角色或未设道号时返回 default。
    """
    try:
        uid = str(event.get_sender_id() or "")
    except Exception:
        uid = ""
    if not uid:
        return default
    try:
        player = await db.get_player_by_id(uid)
        if player:
            name = (getattr(player, "user_name", "") or "").strip()
            if name:
                return name
    except Exception:
        pass
    return default


async def resolve_target(db, event, arg: str = ""):
    """把「@某人 / 道号 / 数字ID」解析成目标玩家，返回 (player 或 None, 候选ID)。

    优先级：
      1. 框架 mentions 里的第三方被 @ 用户（openid 直接就是玩家的 user_id）
      2. 参数按【道号】查（/决斗 李逍遥 也能用）
      3. 参数是纯数字则当作 user_id
    提到的人如果还没建角色，返回 (None, 该 openid)，调用方可据此提示「对方尚未踏入仙途」。
    """
    try:
        sender = str(event.get_sender_id() or "")
    except Exception:
        sender = ""

    mentions = mention_users(event, exclude_ids={sender})
    for mention in mentions:
        player = await db.get_player_by_id(mention["id"])
        if player and player.user_id != sender:
            return player, player.user_id

    text = (arg or "").strip().lstrip("@").strip()
    if text:
        try:
            player = await db.get_player_by_name(text)
        except Exception:
            player = None
        if player and player.user_id != sender:
            return player, player.user_id
        if text.isdigit():
            player = await db.get_player_by_id(text)
            return player, text

    if mentions:
        return None, mentions[0]["id"]
    return None, ""


async def resolve_target_id(db, event, arg: str = "") -> str:
    """只要 ID 的场景（多数 handler 已有自己的「未找到」提示）。"""
    _player, target_id = await resolve_target(db, event, arg)
    return target_id


# 指令常量
CMD_START_XIUXIAN = "我要修仙"
CMD_PLAYER_INFO = "我的信息"
CMD_START_CULTIVATION = "闭关"
CMD_END_CULTIVATION = "出关"
CMD_CHECK_IN = "签到"

# 忙碌状态下允许执行的命令白名单（只能查信息、收菜、领奖）
BUSY_STATE_ALLOWED_COMMANDS = [
    # 基础信息查看
    CMD_PLAYER_INFO, "我的信息", "我的装备", "我的灵兽", "我的洞天", "我的灵田", "我的宗门",
    "银行", "储物戒", "丹药背包", "修仙帮助", "物品信息", "黑市", "天魔状态", "世界Boss状态", "灵眼信息",
    
    # 收菜与领奖（不打架，纯收益）
    CMD_CHECK_IN, "签到", "领取利息", "洞天收取", "收获", "灵眼收取",
    # v7.4 种子商店 / 灵兽喂养（纯花钱/养成，不影响挂机收益）
    "种子商店", "买种子", "喂养灵兽", "一键喂养灵兽", "我的灵兽", "灵兽换养",
    "领取任务奖励", "完成悬赏", "完成探索", "完成历练", "完成宗门任务",
    # v7.0 秘境自身结算/退出指令（原先缺失 → 秘境中发 /完成秘境探索、/退出秘境 会被拦）
    "完成秘境探索", "退出秘境",
    
    # 榜单与状态
    "任务榜", "悬赏状态", "历练状态", "境界排行", "战力排行", "灵石排行", "宗门排行", "存款排行", "贡献排行", "传承排行",
    
    # 关闭状态（必须允许）
    CMD_END_CULTIVATION, "出关", "解卡", "提前退出",

    # 押镖专属（押镖中必须能结算/放弃自己的镖）
    "完成押镖", "放弃押镖", "押镖",

    # 社交回应（双修请求到达时对方可能正忙，必须能回应）
    "接受双修", "拒绝双修",

    # 全服事件查询（魔潮肆虐时也该能看进度）
    "魔潮状态", "抵御魔潮",
]

def player_required(func: Callable[..., Coroutine[any, any, AsyncGenerator[any, None]]]):
    """
    一个装饰器，用于需要玩家登录才能执行的指令。
    它会自动检查玩家是否存在、状态是否空闲（特定指令除外），否则将玩家对象作为参数注入。
    同时检查贷款状态，如有贷款则显示还款提示。
    """
    @wraps(func)
    async def wrapper(self, event: MessageEvent, *args, **kwargs):
        # self 是 Handler 类的实例 (e.g., PlayerHandler)
        player = await self.db.get_player_by_id(event.get_sender_id())

        if not player:
            yield event.plain_result(f"道友尚未踏入仙途，请发送「{CMD_START_XIUXIAN}」开启你的旅程。")
            return

        # v3.24.0 管理员封禁检查（/仙界管理 封禁 写入 admin_ban_{uid}）
        try:
            banned = await self.db.ext.get_system_config(f"admin_ban_{player.user_id}")
            if banned == "1":
                yield event.plain_result("⛔ 你的账号已被天道封禁，如有异议请联系管理员。")
                return
        except Exception:
            pass

        # 检查贷款状态并处理逾期
        loan_warning = await _check_loan_status(self.db, player)
        if loan_warning:
            if loan_warning.get("is_dead"):
                # 玩家因逾期被追杀，删除数据
                yield event.plain_result(loan_warning["message"])
                return
        
        message_text = event.get_message_str().strip()
        
        # ===== 核心状态拦截判定 =====
        user_cd = await self.db.ext.get_user_cd(player.user_id)
        if user_cd and user_cd.type != UserStatus.IDLE:
            # 玩家处于忙碌状态（如闭关、历练、渡劫），检查命令是否在白名单中
            is_allowed = _is_command_allowed(message_text, BUSY_STATE_ALLOWED_COMMANDS)
            
            if not is_allowed:
                status_name = UserStatus.get_name(user_cd.type)
                # v7.0：拦截提示列出该状态专属的结束指令 + 剩余时间（配合动态退出按钮）
                hint = await _busy_state_hint(self.db, player.user_id)
                yield event.plain_result(
                    f"❌ 道友当前正在「{status_name}」，无法分心他顾。\n{hint}")
                return
        
        # 状态检查（兼容旧版 player.state 的判断）
        if player.state == "修炼中":
            is_allowed = _is_command_allowed(message_text, BUSY_STATE_ALLOWED_COMMANDS)
            if not is_allowed:
                yield event.plain_result(f"❌ 道友当前正在「{player.state}」中，无法分心他顾。\n💡 可使用「出关」「我的信息」「签到」「银行」等基础指令。")
                return

        # 将 player 对象作为第一个参数传递给原始函数
        async for result in func(self, player, event, *args, **kwargs):
            yield result
        
        # 如果有贷款警告，在指令执行完后显示
        if loan_warning and loan_warning.get("warning_message"):
            yield event.plain_result(loan_warning["warning_message"])

    return wrapper


def _is_command_allowed(message_text: str, allowed_commands: list) -> bool:
    """检查命令是否在允许列表中"""
    # 兼容带前缀斜杠的情况（如 /签到）
    clean_text = message_text.lstrip("/")
    for cmd in allowed_commands:
        if clean_text.startswith(cmd) or message_text.startswith(cmd):
            return True
    return False


async def _busy_state_hint(db, user_id) -> str:
    """v7.0 忙碌拦截提示：剩余时间 + 该状态专属的「结束状态」指令。

    查不到状态时回落到通用基础指令提示，绝不影响拦截本身。
    """
    fallback = "💡 可使用「我的信息」「签到」「银行」等基础指令。"
    try:
        from ..managers.state_actions import state_exit_info, busy_hint_text
        info = await state_exit_info(db, user_id)
        if not info:
            return fallback
        return busy_hint_text(info)
    except Exception:
        return fallback


async def _check_loan_status(db, player: Player) -> dict:
    """检查玩家贷款状态"""
    try:
        loan = await db.ext.get_active_loan(player.user_id)
        if not loan:
            return None
        
        now = int(time.time())
        due_at = loan["due_at"]
        
        # 检查是否已逾期
        if now > due_at:
            # 使用事务保护，防止并发删除
            await db.begin_immediate()
            try:
                # 重新检查贷款状态
                loan = await db.ext.get_active_loan(player.user_id)
                if not loan or loan["status"] != "active":
                    await db.conn.rollback()
                    return None
                
                if now <= loan["due_at"]:
                    await db.conn.rollback()
                    return None
                
                player_name = player.user_name or "无名道友"
                
                # 删除玩家（级联删除所有关联数据）
                await db.delete_player_cascade(player.user_id)
                
                # 标记贷款逾期
                await db.ext.mark_loan_overdue(loan["id"])
                
                # 记录流水
                await db.ext.add_bank_transaction(
                    player.user_id, "bank_kill", 0, 0,
                    "逾期未还款，被银行追杀致死", now
                )
                
                await db.conn.commit()
                
                loan_type_name = "突破贷款" if loan["loan_type"] == "breakthrough" else "普通贷款"
                
                return {
                    "is_dead": True,
                    "message": (
                        f"💀 银行追杀令 💀\n"
                        f"━━━━━━━━━━━━━━━\n"
                        f"道友【{player_name}】因{loan_type_name}逾期未还\n"
                        f"欠款本金：{loan['principal']:,} 灵石\n"
                        f"━━━━━━━━━━━━━━━\n"
                        f"银行派出的追杀者已将你击杀！\n"
                        f"所有修为和装备化为虚无...\n"
                        f"━━━━━━━━━━━━━━━\n"
                        f"若想重新修仙，请使用「我要修仙」命令"
                    )
                }
            except Exception:
                await db.conn.rollback()
                raise
        
        # 计算剩余时间
        remaining_seconds = due_at - now
        remaining_days = remaining_seconds // 86400
        remaining_hours = (remaining_seconds % 86400) // 3600
        
        # 计算应还金额
        days_borrowed = max(1, (now - loan["borrowed_at"]) // 86400)
        interest = int(loan["principal"] * loan["interest_rate"] * days_borrowed)
        total_due = loan["principal"] + interest
        
        loan_type_name = "突破贷款" if loan["loan_type"] == "breakthrough" else "普通贷款"
        
        # 根据剩余时间设置警告等级
        if remaining_days <= 0:
            urgency = "🔴 紧急"
            time_str = f"{remaining_hours} 小时"
        elif remaining_days <= 1:
            urgency = "🟠 警告"
            time_str = f"{remaining_days} 天 {remaining_hours} 小时"
        else:
            urgency = "🟡 提醒"
            time_str = f"{remaining_days} 天"
        
        warning_message = (
            f"\n━━━━━━━━━━━━━━━\n"
            f"{urgency}【{loan_type_name}还款提醒】\n"
            f"应还金额：{total_due:,} 灵石\n"
            f"剩余时间：{time_str}\n"
            f"⚠️ 逾期将被银行追杀致死！\n"
            f"请使用 /还款 命令还款"
        )
        
        return {
            "is_dead": False,
            "warning_message": warning_message
        }
        
    except Exception:
        return None