# astrbot.api.event 兼容层：AstrMessageEvent / filter / MessageChain / 结果对象
#
# 核心职责：
# 1. 把 ElainaBot 的 core.message.event.Event 包装成 AstrMessageEvent，
#    提供 get_sender_id / get_group_id / get_message_str / plain_result /
#    image_result / send / message_obj 等 AstrBot 兼容方法。
# 2. filter.command 记录指令元数据，供 bootstrap 统一注册为 ElainaBot @handler。
# 3. MessageChain 兼容全服广播的消息链。

import re

from .all import Plain, At  # noqa: F401  (供外部 `from astrbot.api.all import At` 使用)


# ================= 结果对象 =================

class _TextResult:
    """纯文本回复结果（由 bootstrap 消费并调用 event.reply）。"""
    kind = "text"

    def __init__(self, text):
        self.text = text


class _ImageResult:
    """图片回复结果（由 bootstrap 消费并调用图片发送）。"""
    kind = "image"

    def __init__(self, path):
        self.path = path


# ================= 消息链 =================

class MessageChain:
    """AstrBot MessageChain 兼容实现。"""

    def __init__(self, components=None):
        self.components = components or []

    def message(self, msg):
        self.components = [Plain(msg)]
        return self

    def to_text(self):
        parts = []
        for c in self.components:
            if getattr(c, "type", "") == "Plain":
                parts.append(getattr(c, "text", "") or "")
        return "\n".join(p for p in parts if p)


# ================= message_obj =================

class _MessageObj:
    """包装 ElainaBot Event，合成 AstrBot 风格的 .message / .self_id。"""

    def __init__(self, raw_event):
        self.raw = raw_event
        self.self_id = getattr(raw_event, "self_id", None) or ""
        self.message = self._build_components(raw_event)

    def _build_components(self, raw):
        comps = []
        mentions = getattr(raw, "mentions", None) or []
        for m in mentions:
            uid = (getattr(m, "member_openid", None)
                   or getattr(m, "user_openid", None)
                   or getattr(m, "id", None))
            if uid:
                comps.append(At(qq=uid))
        content = getattr(raw, "content", None) or getattr(raw, "raw_content", None) or ""
        if content:
            comps.append(Plain(content))
        return comps


# ================= AstrMessageEvent =================

class AstrMessageEvent:
    """AstrBot 事件对象兼容包装。"""

    def __init__(self, raw_event):
        self._raw = raw_event
        self.message_obj = _MessageObj(raw_event)

    # ---- 用户/群标识 ----
    def get_sender_id(self):
        # ElainaBot 的 event.user_id 为"按身份配置转换后的用户 ID"，可作为稳定主键；
        # 兜底到 user_openid。
        return str(getattr(self._raw, "user_id", None)
                   or getattr(self._raw, "user_openid", None)
                   or "")

    def get_group_id(self):
        gid = getattr(self._raw, "group_id", None)
        return str(gid) if gid else None

    def get_message_str(self):
        return getattr(self._raw, "content", None) or getattr(self._raw, "raw_content", None) or ""

    def get_mentions(self):
        return list(getattr(self._raw, "mentions", None) or [])

    # ---- 结果构造 ----
    def plain_result(self, text):
        return _TextResult(text)

    def image_result(self, path):
        return _ImageResult(path)

    # ---- 直接发送（访问拒绝等场景）----
    async def send(self, text):
        await self._raw.reply(str(text))

    # ---- 透传底层事件 ----
    def __getattr__(self, name):
        return getattr(self._raw, name)


# ================= filter.command =================

_COMMAND_REGISTRY = []


class _Filter:
    """AstrBot filter 兼容：command 装饰器仅记录元数据，不改变被装饰方法。"""

    def command(self, cmd, desc=""):
        def deco(fn):
            _COMMAND_REGISTRY.append({"cmd": cmd, "desc": desc, "func": fn})
            return fn
        return deco


filter = _Filter()


def get_command_registry():
    return list(_COMMAND_REGISTRY)


# ================= 指令正则构造 =================

def build_command_pattern(cmd: str) -> str:
    r"""把指令名转成 ElainaBot @handler 的正则。

    匹配 `/指令` 或 `指令`，并捕获其后的参数（可选）。
    例如 cmd="闭关" -> ^/?闭关(?:\s+(.*))?$
    """
    return r"^/?" + re.escape(cmd) + r"(?:\s+(.*))?$"
