#!/usr/bin/env python3
"""v7.4 种子目录生成：万物可种 + 种子商店数据源。

生成 config/seeds.json，覆盖：
  1. config/items.json 里全部「材料」类物品（157 种）
  2. 现行灵田 6 种灵草（保留原有生长时间与产量，仅补 price）
  3. 只在掉落/配方里出现、items.json 没有的材料（灵草、玄铁、精铁、灵石碎片…）

字段：{rank, price, grow_time, exp_yield, gold_yield, wither_time}
  price      : 压缩后的真实价（items.json 现价优先，缺失则用下方手工价）
  grow_time  : 黄阶 900s / 玄阶 1800s / 地阶 3600s / 天阶 7200s
  exp_yield  : 黄 500 / 玄 2000 / 地 8000 / 天 30000
  gold_yield : 黄 100 / 玄 300 / 地 800 / 天 6000
种子售价 = ceil(price × FARM_CONFIG.SEED_MARKUP)，运行时算，不写死在文件里。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "config" / "seeds.json"

RANK_GROW = {"黄阶": 900, "玄阶": 1800, "地阶": 3600, "天阶": 7200}
RANK_EXP = {"黄阶": 500, "玄阶": 2000, "地阶": 8000, "天阶": 30000}
RANK_GOLD = {"黄阶": 100, "玄阶": 300, "地阶": 800, "天阶": 6000}
WITHER = 172800

# 现有灵田灵草：保留原生长时间/产量（小时 → 秒）
HERBS = {
    "灵草":     {"rank": "黄阶", "price": 120,  "grow_time": 3600,  "exp_yield": 500},
    "血灵草":   {"rank": "黄阶", "price": 400,  "grow_time": 7200,  "exp_yield": 1500, "gold_yield": 300},
    "冰心草":   {"rank": "玄阶", "price": 900,  "grow_time": 14400, "exp_yield": 4000, "gold_yield": 800},
    "火焰花":   {"rank": "玄阶", "price": 2200, "grow_time": 28800, "exp_yield": 10000, "gold_yield": 2000},
    "九叶灵芝": {"rank": "地阶", "price": 6000, "grow_time": 86400, "exp_yield": 30000, "gold_yield": 6000},
    "冰火双生花": {"rank": "天阶", "grow_time": 43200, "exp_yield": 25000, "gold_yield": 8000},
}

# items.json 没有、但游戏里真实存在/掉落的材料（手工给价，随价格曲线压缩后的水位）
EXTRA = {
    "玄铁":      {"rank": "玄阶", "price": 300},
    "精铁":      {"rank": "黄阶", "price": 120},
    "灵石碎片":  {"rank": "黄阶", "price": 20},
    "灵兽毛皮":  {"rank": "黄阶", "price": 260},
    "星辰石":    {"rank": "地阶", "price": 2500},
    "秘境精华":  {"rank": "地阶", "price": 4000},
    "天材地宝":  {"rank": "天阶", "price": 6500},
    "功法残页":  {"rank": "玄阶", "price": 1200},
    "灵兽内丹":  {"rank": "地阶", "price": 5000},
    "妖兽精血":  {"rank": "玄阶", "price": 500},
    "引雷符":    {"rank": "玄阶", "price": 800},
    "空间石":    {"rank": "玄阶", "price": 3000},
    "护府令":    {"rank": "地阶", "price": 10000},
    "强化石":    {"rank": "黄阶", "price": 500},
    "洗练石":    {"rank": "地阶", "price": 2000},
    "极品洗练石": {"rank": "天阶", "price": 6000},
}


def build():
    items = json.loads((ROOT / "config" / "items.json").read_text(encoding="utf-8"))
    catalog = {}

    for row in items.values():
        if not isinstance(row, dict) or row.get("type") != "材料":
            continue
        name = row.get("name")
        if not name:
            continue
        rank = row.get("rank") or "黄阶"
        price = int(row.get("price") or 0) or int(EXTRA.get(name, {}).get("price", 200))
        catalog[name] = {
            "rank": rank, "price": price,
            "grow_time": RANK_GROW.get(rank, 1800),
            "exp_yield": RANK_EXP.get(rank, 2000),
            "gold_yield": RANK_GOLD.get(rank, 300),
            "wither_time": WITHER,
        }

    for name, extra in EXTRA.items():
        if name in catalog:
            continue
        rank = extra.get("rank", "玄阶")
        catalog[name] = {
            "rank": rank, "price": int(extra.get("price", 200)),
            "grow_time": RANK_GROW.get(rank, 1800),
            "exp_yield": RANK_EXP.get(rank, 2000),
            "gold_yield": RANK_GOLD.get(rank, 300),
            "wither_time": WITHER,
        }

    for name, herb in HERBS.items():
        base = catalog.get(name, {})
        rank = herb.get("rank") or base.get("rank") or "黄阶"
        catalog[name] = {
            "rank": rank,
            "price": int(herb.get("price") or base.get("price") or 200),
            "grow_time": int(herb.get("grow_time", RANK_GROW.get(rank, 1800))),
            "exp_yield": int(herb.get("exp_yield", RANK_EXP.get(rank, 2000))),
            "gold_yield": int(herb.get("gold_yield", RANK_GOLD.get(rank, 300))),
            "wither_time": WITHER,
        }

    return catalog


if __name__ == "__main__":
    cat = build()
    OUT.write_text(json.dumps(cat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写入 {OUT.name}：{len(cat)} 种可种植物品")
    rank_count = {}
    for v in cat.values():
        rank_count[v["rank"]] = rank_count.get(v["rank"], 0) + 1
    print("品阶分布:", rank_count)
    for name in ("灵草", "万古铁", "玄铁", "九叶灵芝"):
        print(" ", name, cat.get(name))
