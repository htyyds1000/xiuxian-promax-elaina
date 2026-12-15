# managers/material_catalog.py
"""材料目录 v7.4：炼丹自动采购 / 种子商店 / 云游商人 共用的价格与生长数据源。

数据来自 `config/seeds.json`（由 tools/regen_seeds.py 生成，覆盖
items.json 全部材料 + 灵田灵草 + 只存在于掉落表的材料）。

价格优先级：
    1. `config_manager.items_data[名字]["price"]`（物品信息里的权威价）
    2. `seeds.json[名字]["price"]`
    3. 都没有 → None（调用方按"需自备 / 不估价"处理，不猜价）
"""

import json
from pathlib import Path
from typing import Dict, Optional

from ..compat.api import logger

__all__ = ["MaterialCatalog", "catalog", "DEFAULT_SEED_MARKUP"]

DEFAULT_SEED_MARKUP = 1.15

_SEEDS_FILE = Path(__file__).resolve().parents[1] / "config" / "seeds.json"


class MaterialCatalog:
    """可种植物品 / 材料的统一目录（进程内单例，懒加载）。"""

    def __init__(self, seeds_file: Path = None):
        self._file = seeds_file or _SEEDS_FILE
        self._data: Optional[Dict[str, dict]] = None
        self._items_price: Dict[str, int] = {}

    # -------- 加载 --------

    def attach_items_data(self, items_data: Optional[dict]):
        """挂上 ConfigManager.items_data（按名字索引），用于取权威价。"""
        price_map: Dict[str, int] = {}
        try:
            for key, row in (items_data or {}).items():
                if not isinstance(row, dict):
                    continue
                name = row.get("name") or key
                price = row.get("price")
                if name and isinstance(price, (int, float)) and price > 0:
                    price_map[str(name)] = int(price)
        except Exception as e:  # pragma: no cover
            logger.warning(f"【材料目录】读取物品价格失败: {e}")
        self._items_price = price_map

    def _load(self) -> Dict[str, dict]:
        if self._data is not None:
            return self._data
        data: Dict[str, dict] = {}
        try:
            if self._file.exists():
                raw = json.loads(self._file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data = {k: v for k, v in raw.items() if isinstance(v, dict)}
            else:
                logger.warning(f"【材料目录】{self._file.name} 不存在，种子商店将为空")
        except Exception as e:
            logger.error(f"【材料目录】读取 seeds.json 失败: {e}")
        self._data = data
        return data

    def reload(self):
        self._data = None
        self._load()

    # -------- 查询 --------

    def plantable(self) -> Dict[str, dict]:
        """全部可种植物品（名字 → 生长配置）。"""
        return dict(self._load())

    def names(self) -> list:
        return sorted(self._load().keys())

    def grow_info(self, name: str) -> Optional[dict]:
        return self._load().get(name)

    def rank_of(self, name: str) -> str:
        info = self._load().get(name) or {}
        return info.get("rank", "")

    def price(self, name: str) -> Optional[int]:
        """材料单价：items.json 优先，其次 seeds.json；都没有返回 None。"""
        if not name:
            return None
        p = self._items_price.get(str(name))
        if p:
            return int(p)
        info = self._load().get(str(name)) or {}
        raw = info.get("price")
        if isinstance(raw, (int, float)) and raw > 0:
            return int(raw)
        return None

    def seed_price(self, name: str, markup: float = DEFAULT_SEED_MARKUP) -> Optional[int]:
        """种子售价 = ceil(材料单价 × 加价系数)（默认 +15%，防止买种子倒卖材料）。"""
        base = self.price(name)
        if not base:
            return None
        try:
            markup = max(1.0, float(markup))
        except (TypeError, ValueError):
            markup = DEFAULT_SEED_MARKUP
        return int(base * markup) + (1 if int(base * markup) < base * markup else 0)

    def exp_yield(self, name: str) -> int:
        return int((self._load().get(name) or {}).get("exp_yield", 0) or 0)

    def gold_yield(self, name: str) -> int:
        return int((self._load().get(name) or {}).get("gold_yield", 0) or 0)

    def grow_time(self, name: str) -> int:
        return int((self._load().get(name) or {}).get("grow_time", 1800) or 1800)

    def wither_time(self, name: str) -> int:
        return int((self._load().get(name) or {}).get("wither_time", 172800) or 172800)


# 进程内单例（main.py 启动时 attach_items_data）
catalog = MaterialCatalog()
