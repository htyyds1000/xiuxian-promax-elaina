# compat.api.star 兼容层：Star / Context / StarTools
#
# 说明：
# - Star 是插件基类，XiuXianPlugin 继承它；这里做成透明基类。
# - Context 承载  的"平台管理 + 主动消息"能力，本插件主要用
#   context.send_message(umo, message_chain) 做全服广播。
# - StarTools.get_data_dir 返回数据目录的 pathlib.Path。

from pathlib import Path

from .event import MessageChain

# 当前活跃机器人 AppID（由指令处理入口从 event.appid 回填），
# 供定时任务等无 event 场景发送主动群消息时定位机器人。
_CURRENT_APPID = None


def set_current_appid(appid):
    global _CURRENT_APPID
    if appid:
        _CURRENT_APPID = appid


def get_current_appid():
    return _CURRENT_APPID


class _FakeMeta:
    name = "qq"


class _FakePlatform:
    def meta(self):
        return _FakeMeta()


class _PlatformManager:
    """模拟  的多平台管理器，仅返回一个 QQ 平台。"""

    def get_insts(self):
        return [_FakePlatform()]


class Context:
    """ Context 的最小兼容实现。

    主动消息/广播通过注入的 `_group_sender` 回调完成：
        _group_sender(group_id: str, text: str) -> awaitable
    该回调在 bootstrap 中由 ElainaBot 的群消息 API 注入。
    """

    def __init__(self):
        self.platform_manager = _PlatformManager()
        self._group_sender = None

    def set_group_sender(self, sender):
        self._group_sender = sender

    async def send_message(self, umo, message_chain):
        """发送一条主动消息（全服广播）。

        umo 形如 "qq:GroupMessage:12345"。提取群号后调用 ElainaBot 的
        bot.sender.send_to_group 发送；文本由 MessageChain.to_text() 还原。
        """
        text = message_chain.to_text() if isinstance(message_chain, MessageChain) else str(message_chain)
        if not text:
            return
        group_id = _parse_group_id(umo)
        if not group_id:
            return
        try:
            from core.application import get_app
            app = get_app()
            appid = get_current_appid()
            bot = app.get_bot(appid) if app and appid else None
            if bot:
                await bot.sender.send_to_group(group_id, text)
            elif self._group_sender:
                await self._group_sender(group_id, text)
        except Exception:
            # 广播失败不阻断主流程（与原  逻辑一致，仅告警）
            from . import logger
            logger.warning(f"[shim] 广播发送失败 (群{group_id})", exc_info=True)


def _parse_group_id(umo):
    # umo 形如 "qq:GroupMessage:12345"
    parts = str(umo).split(":")
    if len(parts) >= 3:
        return parts[-1]
    return None


class Star:
    """ 插件基类（透明实现）。"""

    def __init__(self, context=None):
        self.context = context


class StarTools:
    """ StarTools 兼容层。"""

    @staticmethod
    def get_data_dir(name: str) -> Path:
        """返回本插件的数据目录（ElainaBot 约定：插件目录下的 data/）。

        修复：旧实现调用 `ctx.get_data_path()` 少传参数，BaseContext.get_data_path(filename)
        要求必填文件名，必然抛 TypeError，随后被 except 吞掉退化成 `Path.cwd()/data`，
        导致数据库被写到框架根目录 data/ 而不是插件自己的 data/。
        这里优先用 ctx.data_dir，其次按本文件位置推导（compat/api/star.py → 插件根/data）。
        """
        try:
            from core.plugin.context import ctx

            if ctx is not None and getattr(ctx, "data_dir", None):
                return Path(ctx.data_dir)
        except Exception:
            pass
        return Path(__file__).resolve().parents[2] / "data"
