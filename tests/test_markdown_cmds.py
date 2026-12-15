# tests/test_markdown_cmds.py
"""v7.2 指令 Markdown 化回归测试：反引号包住的指令不再产出「代码里的标签」"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from elainabot_xiuxian.utils.markdown_cmds import (  # noqa: E402
    cmd_input_tag, strip_cmd_backticks, linkify_commands,
)

KNOWN = {"闭关", "签到", "黑市购买", "孵化灵兽", "开始历练", "我的信息"}
TAG_CULT = '<qqbot-cmd-input text="/闭关" show="/闭关" />'


class TagTest(unittest.TestCase):
    def test_tag_format(self):
        self.assertEqual(cmd_input_tag("闭关"), TAG_CULT)


class StripBackticksTest(unittest.TestCase):
    def test_strip_simple(self):
        self.assertEqual(strip_cmd_backticks("发送 `/闭关` 体验", KNOWN),
                         "发送 /闭关 体验")

    def test_strip_with_args(self):
        self.assertEqual(strip_cmd_backticks("发送 `/黑市购买 <编号>` 交易", KNOWN),
                         "发送 /黑市购买 <编号> 交易")

    def test_unknown_command_kept(self):
        self.assertEqual(strip_cmd_backticks("`/不存在` 原样", KNOWN), "`/不存在` 原样")

    def test_non_command_code_kept(self):
        self.assertEqual(strip_cmd_backticks("`血量 100/200` 不动", KNOWN),
                         "`血量 100/200` 不动")

    def test_no_backtick_fastpath(self):
        self.assertEqual(strip_cmd_backticks("/闭关", KNOWN), "/闭关")


class LinkifyTest(unittest.TestCase):
    def test_backticked_command_becomes_tag(self):
        out = linkify_commands("👉 下一步：发送 `/闭关` 体验修炼。", KNOWN)
        self.assertEqual(out, f"👉 下一步：发送 {TAG_CULT} 体验修炼。")
        self.assertNotIn("`", out)

    def test_plain_command_becomes_tag(self):
        out = linkify_commands("发送 /签到 试试", KNOWN)
        self.assertEqual(out, '发送 <qqbot-cmd-input text="/签到" show="/签到" /> 试试')

    def test_quote_wrapped_command(self):
        out = linkify_commands("1️⃣ 发送「/签到」(获取灵石)", KNOWN)
        self.assertEqual(out, '1️⃣ 发送「<qqbot-cmd-input text="/签到" show="/签到" />」(获取灵石)')

    def test_args_kept_after_tag(self):
        out = linkify_commands("发送 `/开始历练 巡山问道` 出发", KNOWN)
        self.assertEqual(
            out, '发送 <qqbot-cmd-input text="/开始历练" show="/开始历练" /> 巡山问道 出发')

    def test_unknown_command_untouched(self):
        self.assertEqual(linkify_commands("`/不存在` 保持", KNOWN), "`/不存在` 保持")

    def test_ratio_not_touched(self):
        self.assertEqual(linkify_commands("血量 100/200", KNOWN), "血量 100/200")

    def test_no_slash_fastpath(self):
        self.assertEqual(linkify_commands("没有指令", KNOWN), "没有指令")

    def test_never_emits_tag_inside_backticks(self):
        """核心不变式：输出里不能出现「反引号内嵌标签」。"""
        samples = [
            "发送 `/闭关` 体验",
            "`/黑市购买 <编号>` 与 `/签到`",
            "发送 `/孵化灵兽 <名字>`",
        ]
        for s in samples:
            out = linkify_commands(s, KNOWN)
            self.assertNotIn("`<qqbot-cmd-input", out, msg=s)
            self.assertNotIn("/>`", out, msg=s)


if __name__ == "__main__":
    unittest.main()
