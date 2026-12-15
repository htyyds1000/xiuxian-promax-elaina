# utils/markdown_cmds.py
"""指令文本 → QQ Markdown 可点指令标签（纯函数，便于单测）。

QQ 机器人的 Markdown 里，`<qqbot-cmd-input text="/x" show="/x" />` 会渲染成
可点的蓝字指令；但**行内代码（反引号）内不解析标签** —— 源码里若写成
`` `/闭关` ``，转完就变成 `` `<qqbot-cmd-input … />` ``，客户端会把整串原样
显示成代码。所以这里先把「反引号包住的指令」两侧反引号去掉，再统一转标签。
"""

import re

__all__ = ["CMD_TOKEN_RE", "CODE_CMD_RE", "strip_cmd_backticks", "linkify_commands",
           "cmd_input_tag"]

# /指令名（中文/英文/下划线开头）
CMD_TOKEN_RE = re.compile(r'/([\u4e00-\u9fa5A-Za-z_][\u4e00-\u9fa5A-Za-z0-9_]*)')

# 反引号包起来的指令：`/闭关` 或 `/黑市购买 <编号>`
CODE_CMD_RE = re.compile(r'`(/([\u4e00-\u9fa5A-Za-z_][\u4e00-\u9fa5A-Za-z0-9_]*)[^`]*)`')


def cmd_input_tag(name: str) -> str:
    """单条指令的可点标签。"""
    return f'<qqbot-cmd-input text="/{name}" show="/{name}" />'


def strip_cmd_backticks(text: str, known) -> str:
    """把「`/指令`」两侧反引号去掉；只处理 known 里的真实指令，其余原样保留。"""
    if not text or '`' not in text:
        return text

    def _repl(match):
        name = match.group(2)
        if name not in known:
            return match.group(0)
        return match.group(1)          # 保留内容（含参数），只去掉两侧反引号

    return CODE_CMD_RE.sub(_repl, text)


def linkify_commands(text: str, known) -> str:
    """把正文里形如 /签到 的指令换成可点标签（只认 known 里的指令）。"""
    if not text or '/' not in text:
        return text
    text = strip_cmd_backticks(text, known)

    def _repl(match):
        name = match.group(1)
        if name not in known:
            return match.group(0)
        return cmd_input_tag(name)

    return CMD_TOKEN_RE.sub(_repl, text)
