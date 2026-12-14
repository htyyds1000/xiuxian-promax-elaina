# managers/state_actions.py
"""状态退出动作 v7.0：把「玩家当前状态 → 结束该状态的指令」做成动态数据。

为什么需要它：
    玩家处于忙碌状态（闭关/历练/秘境/宗门任务/押镖）时，除白名单指令外一律被
    `player_required` 拦截，回复只有一句「无法分心他顾」；新用户不知道该打
    「出关 / 完成历练 / 提前退出 / 完成秘境探索 / 退出秘境 / 放弃押镖」中的哪一条。

本模块只做「状态 → 退出指令」的映射与剩余时间计算，不发送任何消息：
    - `state_exit_info(db, uid)`  取当前状态的退出指令（第一行按钮用）
    - `state_exit_row(db, uid)`   直接产出可塞进 reply(buttons=[...]) 的一行按钮
    - `busy_hint_text(info)`      给忙碌拦截文案用的动态提示（列出可点指令）

约定：
    - 只有 `first=True` 的那条回复才会用它（避免同一指令多段回复刷屏）；
    - 空闲(IDLE) 时一律返回 None，现有静态按钮 `_BUTTON_MAP` 完全不受影响；
    - 任何异常都静默回落，不影响正常回复发送。
"""

import time
from typing import Optional, List, Dict, Any

from ..compat.api import logger
from ..models_extended import UserStatus

__all__ = [
    "STATE_EXIT_COMMANDS",
    "STATE_NORMAL_FLOW",
    "state_exit_info",
    "state_exit_row",
    "exit_row_from_info",
    "busy_hint_text",
    "state_exit_line",
    "clear_cache",
    "invalidate",
]

# ===== 状态 → 退出指令（顺序即按钮顺序：第一个为主操作，蓝底高亮） =====
# 注意：这些必须与 main.py 注册的指令名完全一致（本模块不 import main，避免循环依赖）
STATE_EXIT_COMMANDS: Dict[int, List[str]] = {
    UserStatus.CULTIVATING: ["出关"],
    UserStatus.ADVENTURING: ["完成历练", "提前退出"],
    UserStatus.EXPLORING: ["完成秘境探索", "退出秘境"],
    UserStatus.SECT_TASK: ["完成宗门任务"],
    UserStatus.DELIVERING: ["完成押镖", "放弃押镖"],
}

# 该状态「正常流程」自带的指令集合：这些指令被触发时不再追加「可点下方结束」提示行
STATE_NORMAL_FLOW: Dict[int, set] = {
    UserStatus.CULTIVATING: {"出关", "闭关"},
    UserStatus.ADVENTURING: {"完成历练", "提前退出", "开始历练"},
    UserStatus.EXPLORING: {"完成秘境探索", "退出秘境", "提前退出", "探索秘境"},
    UserStatus.SECT_TASK: {"完成宗门任务", "宗门任务"},
    UserStatus.DELIVERING: {"完成押镖", "放弃押镖", "押镖"},
}

# 闭关(0 的 scheduled_time) 之外，这些状态有明确到期时间
_HAS_SCHEDULE = {
    UserStatus.ADVENTURING,
    UserStatus.EXPLORING,
    UserStatus.SECT_TASK,
    UserStatus.DELIVERING,
}

# 无对应退出指令的预留状态（TRIBULATION/RAIDING/SECT_BATTLE）：给出提示但不给按钮
_NO_EXIT_STATES = {
    UserStatus.TRIBULATION,
    UserStatus.RAIDING,
    UserStatus.SECT_BATTLE,
}

# uid -> (过期时间戳, info dict)；忙碌状态在 30 秒内不会变化，缓存避免每条回复都查库
_CACHE: Dict[str, tuple] = {}
_CACHE_TTL = 30


def clear_cache() -> None:
    """清空缓存（状态变更后或测试中使用）。"""
    _CACHE.clear()


def invalidate(uid) -> None:
    """清掉某个玩家的状态缓存（db.ext.set_user_busy/set_user_free 等写入后调用）。

    没有这一步的话，刚「开始历练」后的第一条回复可能仍读到 30 秒前的空闲缓存，
    导致退出按钮不显示。
    """
    if uid is None:
        return
    _CACHE.pop(str(uid), None)


def _remaining_text(seconds: int) -> str:
    """剩余时间文案。"""
    if seconds <= 0:
        return "已可结算"
    minutes = (seconds + 59) // 60
    if minutes < 60:
        return f"剩余 {minutes} 分钟"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"剩余 {hours} 小时 {minutes} 分钟" if minutes else f"剩余 {hours} 小时"
    days, hours = divmod(hours, 24)
    return f"剩余 {days} 天 {hours} 小时" if hours else f"剩余 {days} 天"


async def state_exit_info(db, uid) -> Optional[dict]:
    """查询玩家当前状态的退出指令信息；空闲/异常返回 None。

    返回 dict：
        type          int    UserStatus 值
        status_name   str    状态中文名（如「历练中」）
        primary       str    主操作指令（按钮第一行第一个）
        actions       list   全部退出指令（≤3 个）
        remaining     int    剩余秒数（0 = 随时可结束/无到期时间）
        ready         bool   是否已到结算时间
        normal_flow   set    该状态正常流程指令集合
    """
    if not uid:
        return None
    key = str(uid)
    now = time.time()
    cached = _CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]
    try:
        user_cd = await db.ext.get_user_cd(key)
        if not user_cd or user_cd.type == UserStatus.IDLE:
            info = None
        else:
            stype = user_cd.type
            scheduled = int(getattr(user_cd, "scheduled_time", 0) or 0)
            remaining = 0
            ready = True
            if stype in _HAS_SCHEDULE and scheduled > 0:
                remaining = max(0, scheduled - int(now))
                ready = remaining <= 0
            actions = list(STATE_EXIT_COMMANDS.get(stype, []))
            # 「完成类」指令只有在到点后才有意义：未到点时主操作换成提前退出/放弃类
            if remaining > 0 and len(actions) >= 2:
                actions = [actions[1], actions[0]]
            info = {
                "type": int(stype),
                "status_name": UserStatus.get_name(stype),
                "actions": actions,
                "primary": actions[0] if actions else "",
                "remaining": remaining,
                "ready": ready,
                "has_exit": bool(actions),
                "normal_flow": STATE_NORMAL_FLOW.get(stype, set()),
                "reserved": stype in _NO_EXIT_STATES,
            }
        _CACHE[key] = (now + _CACHE_TTL, info)
        return info
    except Exception as e:  # pragma: no cover - 状态查询失败不影响回复
        logger.warning(f"【修仙插件】读取玩家状态失败（退出按钮将不显示）: {e}")
        return None


def _button(label: str, primary: bool) -> dict:
    return {
        "text": label,
        "data": f"/{label}",
        "type": 2,
        "style": 4 if primary else 1,
        "enter": True,
    }


def exit_row_from_info(info: Optional[dict]) -> Optional[List[dict]]:
    """由已查到的 info 直接产出按钮行（避免二次查询）。"""
    if not info or not info.get("actions"):
        return None
    return [_button(label, i == 0) for i, label in enumerate(info["actions"][:3])]


async def state_exit_row(db, uid) -> Optional[List[dict]]:
    """产出「结束状态」按钮行（1 行，最多 3 个按钮）；空闲/无指令返回 None。"""
    return exit_row_from_info(await state_exit_info(db, uid))


def state_exit_line(info: Optional[dict], cmd: str = "", content: str = "") -> str:
    """正文末尾的「当前状态 + 结束指令」提示行；不需要时返回空串。

    触发指令本身就是该状态的正常流程指令（如 /完成历练、/出关）时不追加，
    避免「让你去点完成历练」这种自相矛盾的提示。
    """
    if not info:
        return ""
    if cmd and cmd in (info.get("normal_flow") or set()):
        return ""
    actions = info.get("actions") or []
    if not actions:
        return ""
    primary = actions[0]
    # 正文里已经写了这条退出指令（忙碌拦截文案/指令报错里自带）就不再重复
    if content and (f"/{primary}" in content or "结束状态" in content):
        return ""
    remain = _remaining_text(info["remaining"]) if info.get("remaining") else ""
    head = f"⏳ 当前状态「{info['status_name']}」"
    if remain:
        head += f"（{remain}）"
    return f"{head}，可点下方按钮：" + " / ".join(f"/{a}" for a in actions)


def busy_hint_text(info: dict, cmd: str = "") -> str:
    """忙碌拦截文案里的动态提示行：剩余时间 + 可点的结束指令。"""
    if not info:
        return "💡 可使用「我的信息」「签到」「银行」等基础指令。"
    actions = info.get("actions") or []
    parts = []
    if info.get("remaining"):
        parts.append(f"⏳ {info['status_name']}：{_remaining_text(info['remaining'])}")
    elif info.get("status_name"):
        parts.append(f"⏳ 当前状态：{info['status_name']}")
    if actions:
        parts.append("结束状态：" + " / ".join(f"/{a}" for a in actions))
    else:
        parts.append("该状态暂无不影响收益的退出方式，请等待自动结束")
    parts.append("基础指令：/我的信息 /签到 /银行")
    return "💡 " + "　".join(parts)
