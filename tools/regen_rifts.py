#!/usr/bin/env python3
"""v7.4 秘境阶梯：每两个大境界一档，第一档筑基·金丹（L10），不再有筑基以下秘境。

规则：
  avg   = 2 × max(2500, 0.15 × exp_needed[required_level])
  exp   = [0.8×avg, 1.25×avg]   （取整到 100）
  gold  = exp × 0.4             （取整到 100）
  duration = 20/25/30/30/30/30 分钟（全部 ≤30 分钟）

同时打印可直接粘进 data/migration.py 的 SQL 行。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEVEL = ROOT / "config" / "level_config.json"
RIFT_CFG = ROOT / "config" / "rift_config.json"

# (id, 名称, 需境界, 覆盖大境界, 时长秒)
RIFTS = [
    (1, "玄冰地宫", 10, "筑基 · 金丹", 1200),
    (2, "星陨魔渊", 16, "元婴 · 化神", 1500),
    (3, "九幽炼狱", 22, "炼虚 · 合体", 1800),
    (4, "大罗天宫", 28, "大乘 · 渡劫", 1800),
    (5, "太虚仙境", 32, "地仙 · 天仙", 1800),
    (6, "混元道场", 34, "大罗金仙 · 混元大罗金仙", 1800),
]


def _round100(v):
    return max(100, int(round(v / 100.0)) * 100)


def needs():
    data = json.loads(LEVEL.read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else list(data.values())
    return [int(r.get("exp_needed", 0) or 0) for r in rows]


def build_rows():
    nd = needs()
    out = []
    for rid, name, req, realms, dur in RIFTS:
        avg = 2 * max(2500, int(nd[min(req, len(nd) - 1)] * 0.15))
        lo = _round100(avg * 0.8)
        hi = _round100(avg * 1.25)
        out.append({
            "id": rid, "name": name, "required_level": req, "realms": realms,
            "duration": dur,
            "exp": [lo, hi],
            "gold": [_round100(lo * 0.4), _round100(hi * 0.4)],
        })
    return out


def write_config(rows):
    cfg = json.loads(RIFT_CFG.read_text(encoding="utf-8")) if RIFT_CFG.exists() else {}
    cfg["default_duration"] = 1800
    cfg["daily_explores"] = 0          # 0 = 无限次
    cfg["rifts"] = [
        {"id": r["id"], "name": r["name"], "level": i + 1,
         "required_level": r["required_level"], "realms": r["realms"],
         "duration": r["duration"],
         "exp_range": r["exp"], "gold_range": r["gold"]}
        for i, r in enumerate(rows)
    ]
    RIFT_CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sql_rows(rows):
    lines = []
    for r in rows:
        rewards = json.dumps({"exp": r["exp"], "gold": r["gold"], "duration": r["duration"]},
                             ensure_ascii=False)
        lines.append(
            f'    ({r["id"]}, "{r["name"]}", {r["id"]}, {r["required_level"]}, '
            f"'{rewards}'),")
    return "\n".join(lines)


if __name__ == "__main__":
    rows = build_rows()
    write_config(rows)
    for r in rows:
        print(f'  #{r["id"]} {r["name"]:<6} 需境界{r["required_level"]:>3} ({r["realms"]}) '
              f'{r["duration"] // 60:>2}分 修为 {r["exp"][0]:>12,}-{r["exp"][1]:<12,} '
              f'灵石 {r["gold"][0]:>12,}-{r["gold"][1]:<12,}')
    print("\n--- migration SQL rows ---")
    print(sql_rows(rows))
