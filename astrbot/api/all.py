# astrbot.api.all 兼容层：消息组件 Plain / At


class Plain:
    """纯文本消息组件。"""
    type = "Plain"

    def __init__(self, text=""):
        self.text = text or ""


class At:
    """@ 提及消息组件。

    属性 qq / target / uin 供 main.py._extract_at_target 读取，
    取第一个非空值作为被 @ 用户 ID。
    """
    type = "At"

    def __init__(self, qq=None, target=None, uin=None, **kwargs):
        self.qq = qq
        self.target = target
        self.uin = uin
