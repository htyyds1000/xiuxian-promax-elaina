# astrbot.api 兼容层：logger + AstrBotConfig

import logging

# ElainaBot 使用标准 logging；这里统一一个 logger 名，便于日志聚合。
logger = logging.getLogger("elainabot.xiuxian")


class AstrBotConfig:
    """AstrBot 配置对象的兼容实现（dict 语义）。"""

    def __init__(self, data=None):
        self._data = data or {}

    def get(self, key, default=None):
        return self._data.get(key, default)

    def __getitem__(self, key):
        return self._data[key]

    def __setitem__(self, key, value):
        self._data[key] = value

    def __contains__(self, key):
        return key in self._data

    def __repr__(self):
        return repr(self._data)
