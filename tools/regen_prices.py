#!/usr/bin/env python3
"""v7.4 价格曲线压缩：让高价物品在当前游戏周期买得起。

规则：price <= 1000 不动；price > 1000 时 new = round(1000 × (price/1000)^0.6)
  （2,000 → 1,516；100,000 → 15,849；3,000,000 → 131,000；10^10 → 15,845,000）

作用于 config/ 下 7 个物品/丹药/装备配置，保留键序与其它字段（indent=2）。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["items.json", "weapons.json", "techniques.json", "pills.json",
         "exp_pills.json", "utility_pills.json", "storage_rings.json"]
THRESHOLD = 1000
EXPONENT = 0.6


def compress(price):
    try:
        price = int(price)
    except (TypeError, ValueError):
        return None
    if price <= THRESHOLD:
        return price
    return max(THRESHOLD + 1, int(round(THRESHOLD * (price / THRESHOLD) ** EXPONENT)))


def run():
    changed = {}
    for name in FILES:
        path = ROOT / "config" / name
        if not path.exists():
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        rows = raw if isinstance(raw, list) else list(raw.values())
        n = 0
        for row in rows:
            if not isinstance(row, dict) or "price" not in row:
                continue
            new = compress(row.get("price"))
            if new is not None and new != row["price"]:
                row["price"] = new
                n += 1
        path.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        changed[name] = n
    return changed


if __name__ == "__main__":
    res = run()
    for k, v in res.items():
        print(f"  {k:20s} 改价 {v} 条")
    print("价格压缩完成")
