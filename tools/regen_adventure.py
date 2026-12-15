#!/usr/bin/env python3
"""v7.4 历练配置重生成：时长压到 10–25 分钟、休整清零、奖励按境界重算。

用法：python3 tools/regen_adventure.py [--check]

规则（详见 docs/数值调整-v7.4.md）：
  时长      : 风险 低/中/高/极高 → 600 / 900 / 1200 / 1500 秒（全部 ≤30 分钟）
  休整      : fatigue_cooldown = 0（彻底无休整）
  修为目标  : max(2500, round(exp_needed[min_level] × 0.15 × 风险系数))
  灵石目标  : max(200,  round(突破资费(min_level) × 1.2 × 风险系数))
  拆分      : 60% → base_*_per_min（= 目标×0.6/分钟数），40% → completion_bonus
  level_bonus_exp / level_bonus_gold = 0（奖励已按境界缩放，不再二次叠加）
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADV = ROOT / "config" / "adventure_config.json"
LEVEL = ROOT / "config" / "level_config.json"

RISK_MULT = {"低": 0.8, "中": 1.0, "高": 1.25, "极高": 1.5}
RISK_DURATION = {"低": 600, "中": 900, "高": 1200, "极高": 1500}
DEFAULT_RISK = "中"
EXP_RATIO = 0.15
GOLD_RATIO = 1.2
EXP_FLOOR = 2500
GOLD_FLOOR = 200


def load_needs():
    data = json.loads(LEVEL.read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else list(data.values())
    return [int(r.get("exp_needed", 0) or 0) for r in rows]


def breakthrough_cost(needs, level):
    nxt = needs[min(level + 1, len(needs) - 1)]
    return 1000 + level * 800 + int(nxt * 0.002)


def targets(needs, level, risk):
    mult = RISK_MULT.get(risk, 1.0)
    base = needs[min(level, len(needs) - 1)]
    if base <= 0:
        base = needs[1] if len(needs) > 1 else 500
    exp = max(EXP_FLOOR, round(base * EXP_RATIO * mult))
    gold = max(GOLD_FLOOR, round(breakthrough_cost(needs, level) * GOLD_RATIO * mult))
    return exp, gold


def regen():
    cfg = json.loads(ADV.read_text(encoding="utf-8"))
    needs = load_needs()
    routes = cfg.get("routes", [])
    for r in routes:
        level = int(r.get("min_level", 0) or 0)
        risk = r.get("risk", DEFAULT_RISK)
        duration = RISK_DURATION.get(risk, RISK_DURATION[DEFAULT_RISK])
        exp_total, gold_total = targets(needs, level, risk)
        minutes = max(1, duration // 60)
        base_exp = max(1, round(exp_total * 0.6 / minutes))
        base_gold = max(1, round(gold_total * 0.6 / minutes))
        r["duration"] = duration
        r["fatigue_cooldown"] = 0
        r["base_exp_per_min"] = base_exp
        r["base_gold_per_min"] = base_gold
        r["level_bonus_exp"] = 0
        r["level_bonus_gold"] = 0
        r["completion_bonus"] = {
            "exp": max(0, exp_total - base_exp * minutes),
            "gold": max(0, gold_total - base_gold * minutes),
        }
    ADV.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return routes


if __name__ == "__main__":
    routes = regen()
    needs = load_needs()
    print(f"已重写 {len(routes)} 条历练路线")
    for r in sorted(routes, key=lambda x: x.get("min_level", 0)):
        if r["min_level"] in (0, 3, 10, 15, 21, 30, 31):
            exp, gold = targets(needs, r["min_level"], r["risk"])
            print(f"  L{r['min_level']:>2} {r['name']:<8} {r['risk']:<3} "
                  f"{r['duration'] // 60:>2}分 修为~{exp:>12,} 灵石~{gold:>10,}")
