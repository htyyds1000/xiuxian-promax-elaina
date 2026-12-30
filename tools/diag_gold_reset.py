#!/usr/bin/env python3
"""排查「背包灵石变成 1000」：把每位玩家的关键字段打出来并给出判定。

用法：
    python3 tools/diag_gold_reset.py <数据库路径> [道号关键词]

数据库路径一般在：
    data/plugin_data/elainabot_xiuxian/xiuxian_data_lite.db
    （旧版默认是 plugins/elainabot_xiuxian/data/xiuxian_data_lite.db）

代码里只有两条路径会把灵石变成固定的小数值：
  1) /飞升（转生）：reincarnation_manager 明确写 player.gold = 1000
     → 这类玩家 reincarnation_count >= 1，且 level_index = 0、experience = 0
  2) 角色被删除后重建（突破真死 / 贷款逾期被杀 / 弃道重修）：
     新角色灵石 = 配置 VALUES.INITIAL_GOLD（默认 100；服务端若改成 1000 就是 1000）
     → 这类玩家 reincarnation_count = 0、level_index = 0、experience = 0，
       且能从 bank_loans / bank_transactions(bank_kill) 找到线索
其余所有加减灵石的地方走的都是原子 add/deduct，不会写成固定值。
"""
import sqlite3
import sys
import time


def col(cur, table, name):
    cur.execute(f"PRAGMA table_info({table})")
    return name in {r[1] for r in cur.fetchall()}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    db = sys.argv[1]
    kw = sys.argv[2] if len(sys.argv) > 2 else ""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    has_reinc = col(cur, "players", "reincarnation_count")
    select = ["user_id", "user_name", "level_index", "experience", "gold", "last_check_in_date"]
    if has_reinc:
        select.append("reincarnation_count")
    if col(cur, "players", "fate_points"):
        select.append("fate_points")
    sql = f"SELECT {', '.join(select)} FROM players"
    params = []
    if kw:
        sql += " WHERE user_name LIKE ? OR user_id LIKE ?"
        params = [f"%{kw}%", f"%{kw}%"]
    sql += " ORDER BY gold ASC"
    cur.execute(sql, params)
    rows = cur.fetchall()
    if not rows:
        print("没查到玩家（检查路径 / 关键词）")
        return

    print(f"共 {len(rows)} 名玩家（按灵石升序）\n")
    for r in rows:
        uid = r["user_id"]
        gold = r["gold"] or 0
        rc = (r["reincarnation_count"] if "reincarnation_count" in r.keys() else 0) or 0
        # 逾期/被杀线索
        killed, loan_note = 0, ""
        try:
            cur.execute(
                "SELECT COUNT(*) FROM bank_transactions WHERE user_id=? AND trans_type='bank_kill'", (uid,))
            killed = cur.fetchone()[0]
        except Exception:
            pass
        try:
            cur.execute("SELECT COUNT(*), MAX(due_at) FROM bank_loans WHERE user_id=? AND status!='closed'", (uid,))
            n, due = cur.fetchone()
            if n:
                state = "逾期中" if due and due < int(time.time()) else "未到期"
                loan_note = f" 贷款{state}"
        except Exception:
            pass

        verdict = ""
        if gold == 1000:
            if rc >= 1 and (r["level_index"] or 0) == 0:
                verdict = " ← 像是 /飞升 过（飞升会把灵石重置为 1000，属设计）"
            elif rc == 0 and (r["level_index"] or 0) == 0 and (r["experience"] or 0) == 0:
                verdict = " ← 像是角色被重建（真死/贷款逾期/弃道重修）后按 INITIAL_GOLD 发的"
                if killed:
                    verdict += f"，库里有 {killed} 条银行注销记录"
        print(f"[{r['user_name'] or '无名'}] uid={uid} 境界={r['level_index']} 修为={r['experience']:,} "
              f"灵石={gold:,} 周目={rc}{loan_note}{verdict}")

    # ---- 巢穴（妖兽洗劫）线索：全服灵石被磨成 1000 的唯一机制 ----
    print("\n【巢穴 / 全服洗劫线索】system_config 里 nest* 键：")
    try:
        cur.execute("SELECT key, value FROM system_config WHERE key LIKE 'nest%' ORDER BY key")
        keys = cur.fetchall()
        if not keys:
            print("  （没有 nest* 键：说明开服以来没跑过巢穴活动，或不在这台机器上）")
        for k in keys:
            print(f"  {k['key']} = {str(k['value'])[:120]}")
    except Exception as e:
        print("  读取失败:", e)

    print("\n【全服灵石总量】")
    try:
        cur.execute("SELECT COUNT(*) n, SUM(gold) s, MIN(gold) mn, MAX(gold) mx FROM players")
        r = cur.fetchone()
        print(f"  玩家 {r['n']} 人，灵石总量 {r['s'] or 0:,}，最少 {r['mn'] or 0:,}，最多 {r['mx'] or 0:,}")
        if r["n"] and (r["s"] or 0) and (r["mx"] or 0) <= 1000:
            print("  ⚠️ 所有人都不超过 1000 —— 典型的「全服洗劫刷到底」特征（见上面 nest_settled_* 键）")
    except Exception as e:
        print("  读取失败:", e)

    print("\n判定方法：")
    print("  · 周目>=1 且境界=0        → 走的是 /飞升（gold=1000 是写死的设计值）")
    print("  · 周目=0 且境界=0 修为=0  → 角色被删过（真死/贷款逾期/弃道重修），重建时按 INITIAL_GOLD 发钱")
    print("  · 两者都不是还要查        → 把该玩家道号发我，我再逐个指令复现")
    conn.close()


if __name__ == "__main__":
    main()
