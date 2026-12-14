# tests/test_self_rank.py
"""v7.1「我的排名」回归测试：统一排版、底部追加、各榜单名次计算"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from elainabot_xiuxian.managers.self_rank import (  # noqa: E402
    format_my_rank, append_my_rank, MY_RANK_EMPTY,
)


class FormatMyRankTest(unittest.TestCase):
    def test_ranked(self):
        self.assertEqual(format_my_rank(3, 120, "修为 1,234"),
                         "🙋 我的排名：第 3 名 / 共 120 人（修为 1,234）")

    def test_ranked_no_detail(self):
        self.assertEqual(format_my_rank(1, 5), "🙋 我的排名：第 1 名 / 共 5 人")

    def test_unit_for_sect(self):
        self.assertEqual(format_my_rank(2, 9, "建设度 100", unit="个宗门"),
                         "🙋 我的排名：第 2 名 / 共 9 个宗门（建设度 100）")

    def test_unranked(self):
        self.assertEqual(format_my_rank(None, 10, "存款 0 灵石"),
                         "🙋 我的排名：未上榜（存款 0 灵石）")
        self.assertEqual(format_my_rank(0, 10), "🙋 我的排名：未上榜")

    def test_unranked_note_priority(self):
        self.assertEqual(format_my_rank(None, 10, "x", empty_note="尚未加入宗门"),
                         "🙋 我的排名：未上榜（尚未加入宗门）")


class AppendMyRankTest(unittest.TestCase):
    LINE = "🙋 我的排名：第 2 名 / 共 3 人（修为 5）"

    def test_append_at_bottom(self):
        text = "📊 榜单\n1. 甲\n2. 乙"
        out = append_my_rank(text, self.LINE)
        self.assertTrue(out.endswith(self.LINE))
        self.assertIn("━━━━━━━━━━━━━━━\n" + self.LINE, out)

    def test_insert_before_trailing_hint(self):
        text = "📊 榜单\n1. 甲\n━━━━━━━━━━━━━━━\n💡 提示一行"
        out = append_my_rank(text, self.LINE)
        lines = out.split("\n")
        self.assertEqual(lines[-1], "💡 提示一行")
        self.assertEqual(lines[-2], self.LINE)

    def test_insert_before_multiple_tail_hints(self):
        text = "📊 榜单\n1. 甲\n💡 提示一\n📌 提示二"
        out = append_my_rank(text, self.LINE)
        lines = out.split("\n")
        self.assertEqual(lines[-2:], ["💡 提示一", "📌 提示二"])
        self.assertEqual(lines[-3], self.LINE)

    def test_no_duplicate(self):
        text = f"📊 榜单\n{self.LINE}"
        out = append_my_rank(text, self.LINE)
        self.assertEqual(out.count(self.LINE), 1)

    def test_empty_inputs(self):
        self.assertEqual(append_my_rank("", self.LINE), self.LINE)
        self.assertEqual(append_my_rank("📊 榜单", ""), "📊 榜单")

    def test_constant(self):
        self.assertTrue(MY_RANK_EMPTY.startswith("🙋 我的排名："))


if __name__ == "__main__":
    unittest.main()
