# managers/self_rank.py
"""「我的排名」统一排版 v7.1：所有排行榜最底部追加玩家自己的当前名次。

各榜单数据源不同（玩家表 / 宗门表 / system_config 计数键 / 赛季快照…），
所以「怎么算名次」留在各自 manager 里，这里只负责两件事：
    1. `format_my_rank()` —— 把 (名次, 总人数, 数值说明) 排版成统一的一行；
    2. `append_my_rank()` —— 把这一行贴到榜单文本的**最底部**（末尾的 💡 提示行之前）。

统一文案：
    🙋 我的排名：第 7 名 / 共 128 人（修为 12,345）
    🙋 我的排名：未上榜（修为 0，全服 128 人中排第 129）
"""

from typing import Optional

__all__ = ["format_my_rank", "append_my_rank", "MY_RANK_EMPTY"]

MY_RANK_EMPTY = "🙋 我的排名：暂无上榜数据（参与后即会计入）"


def format_my_rank(rank: Optional[int], total: Optional[int] = None,
                   detail: str = "", *, unit: str = "人",
                   empty_note: str = "") -> str:
    """按统一格式输出「我的排名」一行。

    Args:
        rank: 1 起的名次；None 或 <=0 表示未上榜
        total: 参与排行的总数
        detail: 数值说明（如「修为 12,345」）
        unit: 总数单位（人 / 个宗门）
        empty_note: 未上榜时的补充说明
    """
    detail = (detail or "").strip()
    if not rank or rank <= 0:
        tail = f"（{empty_note or detail}）" if (empty_note or detail) else ""
        return f"🙋 我的排名：未上榜{tail}"
    head = f"🙋 我的排名：第 {int(rank)} 名"
    if total and total > 0:
        head += f" / 共 {int(total)} {unit}"
    return head + (f"（{detail}）" if detail else "")


def append_my_rank(text: str, line: str) -> str:
    """把「我的排名」块贴到榜单最底部（若末尾是 💡 提示行，则插在它前面）。

    文本里已经有同一行时不重复追加。
    """
    if not text:
        return line or text
    if not line:
        return text
    if line in text:
        return text

    lines = text.split("\n")
    # 找到末尾连续的提示行（以 💡/📌 开头）区块，插到它前面
    tail_start = len(lines)
    i = len(lines) - 1
    while i >= 0:
        s = lines[i].strip()
        if s.startswith("💡") or s.startswith("📌"):
            tail_start = i
            i -= 1
            continue
        break
    block = ["━━━━━━━━━━━━━━━", line]
    if tail_start == len(lines):
        return "\n".join(lines + block)
    return "\n".join(lines[:tail_start] + block + lines[tail_start:])
