# managers/gold_guard.py
"""v7.5 灵石守卫：指令级「全服灵石骤降」护栏。

背景：反馈「发两次 /灵石排行 后全部玩家灵石变 1000」。当时全仓库唯一能写出
「全服统一 1000」的是妖兽巢穴洗劫（MIN_KEEP=1000），已修；但为了「无论什么原因
都别再发生」，这里再加一道运行时护栏：

    每条指令执行前后各取一次「每位玩家的灵石」，若本次指令让
      · 至少有 MIN_AFFECTED(3) 名玩家掉钱，且
      · 全服灵石总量下降超过 DROP_RATIO(30%)，且
      · 绝对下降超过 MIN_DROP(50,000)
    就判定为异常（典型的"全服洗劫/抹平"特征），自动把这些玩家的灵石**回滚**到指令前
    的数值并打 ERROR 日志 + 在群里告警。

为什么要求「至少 3 名玩家掉钱」：
    正常消费（买丹药/升级洞天/喂灵兽/银行存灵石）只动 1 个人的灵石；
    巢穴洗劫一次只扣 5%，远低于 30% 阈值；
    所以不会误伤正常玩法，只有"一次性把很多人灵石砍掉一大截"才会触发。
"""

from typing import Dict, List, Optional, Tuple

from ..compat.api import logger

__all__ = ["GoldGuard", "DEFAULT_DROP_RATIO", "DEFAULT_MIN_DROP", "MIN_AFFECTED"]

DEFAULT_DROP_RATIO = 0.30      # 全服总量下降比例阈值
DEFAULT_MIN_DROP = 50_000      # 绝对下降金额阈值（防小服误触发）
MIN_AFFECTED = 3               # 至少影响几名玩家才算"全服级"异常
ENABLED_KEY = "GOLD_GUARD_ENABLED"
RATIO_KEY = "GOLD_GUARD_DROP_RATIO"


class GoldGuard:
    """指令前后的灵石快照 / 异常检测 / 回滚。"""

    def __init__(self, db, config: dict = None, cmd: str = ""):
        self.db = db
        self.config = config or {}
        self.cmd = cmd
        self._snap: Optional[Dict[str, int]] = None

    # ---------- 配置 ----------

    def enabled(self) -> bool:
        try:
            from ..utils.conf import conf_bool
            return conf_bool(self.config, "VALUES", ENABLED_KEY, True)
        except Exception:
            return True

    def drop_ratio(self) -> float:
        try:
            from ..utils.conf import conf_float
            ratio = conf_float(self.config, "VALUES", RATIO_KEY, DEFAULT_DROP_RATIO)
            return min(0.9, max(0.05, ratio))
        except Exception:
            return DEFAULT_DROP_RATIO

    # ---------- 快照 ----------

    async def snapshot(self) -> Dict[str, int]:
        """取一次「每位玩家的灵石」快照（失败返回空 dict，绝不影响主流程）。"""
        try:
            async with self.db.conn.execute("SELECT user_id, gold FROM players") as cur:
                rows = await cur.fetchall()
            self._snap = {str(r[0]): int(r[1] or 0) for r in rows}
        except Exception as e:
            logger.warning(f"【灵石守卫】快照失败（本轮不设防）: {e}")
            self._snap = {}
        return self._snap

    # ---------- 检测 ----------

    async def inspect(self) -> Optional[dict]:
        """对比快照，返回异常信息；正常返回 None。"""
        snap = self._snap
        if not snap:
            return None
        try:
            async with self.db.conn.execute("SELECT user_id, gold FROM players") as cur:
                rows = await cur.fetchall()
            now = {str(r[0]): int(r[1] or 0) for r in rows}
        except Exception as e:
            logger.warning(f"【灵石守卫】复查失败: {e}")
            return None

        victims: List[Tuple[str, int, int]] = []
        total_before = 0
        total_after = 0
        for uid, before in snap.items():
            total_before += before
            after = now.get(uid, before)
            total_after += after
            if after < before:
                victims.append((uid, before, after))

        drop = total_before - total_after
        if len(victims) < MIN_AFFECTED:
            return None
        if drop <= 0:
            return None
        if drop < DEFAULT_MIN_DROP:
            return None
        ratio = drop / total_before if total_before > 0 else 0.0
        if ratio < self.drop_ratio():
            return None
        return {
            "cmd": self.cmd,
            "affected": len(victims),
            "drop": drop,
            "ratio": ratio,
            "total_before": total_before,
            "total_after": total_after,
            "victims": victims,
        }

    # ---------- 回滚 ----------

    async def rollback(self, info: dict) -> int:
        """把掉钱的玩家灵石恢复成指令前的数值（只恢复减少的，不碰增加的）。

        返回恢复成功的玩家数。
        """
        restored = 0
        try:
            victims = info.get("victims") or []
            for uid, before, _after in victims:
                try:
                    cur = await self.db.conn.execute(
                        "UPDATE players SET gold = ? WHERE user_id = ? AND gold < ?",
                        (before, uid, before))
                    if getattr(cur, "rowcount", 0):
                        restored += 1
                except Exception as e:
                    logger.error(f"【灵石守卫】回滚 {uid} 失败: {e}")
            await self.db.conn.commit()
        except Exception as e:
            logger.error(f"【灵石守卫】回滚异常: {e}")
        return restored

    # ---------- 一步到位 ----------

    async def check_and_guard(self) -> Tuple[bool, str]:
        """检测 + 需要时回滚，返回 (是否触发拦截, 告警文案)。"""
        if not self.enabled():
            return False, ""
        info = await self.inspect()
        if not info:
            return False, ""
        restored = await self.rollback(info)
        pct = info["ratio"] * 100
        alert = (
            f"⚠️【灵石守卫】检测到异常灵石流失，已自动回滚！\n"
            f"━━━━━━━━━━━━━━━\n"
            f"触发指令：/{info['cmd']}\n"
            f"受影响玩家：{info['affected']} 人（共减少 {info['drop']:,} 灵石，占全服 {pct:.0f}%）\n"
            f"已恢复：{restored} 人的灵石回到指令执行前的数值\n"
            f"━━━━━━━━━━━━━━━\n"
            f"💡 若确认是正常扣款，可在配置页关闭 VALUES.{ENABLED_KEY}，"
            f"或调高 VALUES.{RATIO_KEY}"
        )
        logger.error(
            f"【灵石守卫】劫持到异常灵石流失 —— 指令=/{info['cmd']}，"
            f"影响 {info['affected']} 人，减少 {info['drop']:,} 灵石（{pct:.0f}%），"
            f"已回滚 {restored} 人。")
        return True, alert
