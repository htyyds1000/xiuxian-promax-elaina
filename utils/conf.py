# utils/conf.py
"""配置读取小工具：统一从插件配置 dict 里按「分组 -> 键」取值并做类型兜底。

迁移到 ElainaBot 后配置来自 data/config.yaml，实际内容由 _conf_schema.json 决定
（原 AstrBot 版的 14 组 79 项）。这些 helper 让各 manager 安全地读配置：
类型不对 / 缺失 / 配置对象不是 dict 时一律回落到调用方给的默认值。
"""


def conf_group(config, group) -> dict:
    """取一个配置分组，保证返回 dict。"""
    try:
        value = (config or {}).get(group)
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def conf_get(config, group, key, default=None):
    """取配置项；值为 None 时回落到 default。"""
    group_data = conf_group(config, group)
    value = group_data.get(key, default)
    return default if value is None else value


def conf_int(config, group, key, default: int) -> int:
    try:
        return int(conf_get(config, group, key, default))
    except (TypeError, ValueError):
        return default


def conf_float(config, group, key, default: float) -> float:
    try:
        return float(conf_get(config, group, key, default))
    except (TypeError, ValueError):
        return default


def conf_bool(config, group, key, default: bool) -> bool:
    value = conf_get(config, group, key, default)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on", "是", "开")
    return bool(value)


def conf_list(config, group, key, default=None):
    value = conf_get(config, group, key, default if default is not None else [])
    return value if isinstance(value, list) else (default if default is not None else [])
