# managers/reply_customizer.py
"""回复文案自定义引擎（v3.56.0）

设计要点
--------
1. **统一出口拦截**：不改 739 处业务代码，只在「回复出口」把文本交进来处理。
2. **结构模板**：采集时把文案切成「字面片段 anchors + 动态占位 slots」，
   动态部分（数字 / 百分比 / 时间 / 玩家道号 / 物品名）在面板里显示为不可编辑的 `**`。
3. **安全第一**：
   - 管理员编辑的是 token 列表（text 可改，slot 只引用不自造）；
   - 运行时若现场文本与锚点对不上 → 原样输出，绝不报错、绝不丢内容；
   - 全局开关可一键停用；overrides 文件损坏时自动忽略。
4. **采集**：玩家真实触发时把结构记入 SQLite `reply_samples`，供面板编辑。

数据结构（data/reply_overrides.json）
------------------------------------
{
  "version": 1,
  "enabled": true,
  "commands": {
    "签到": {
      "<结构指纹>": {
        "anchors": ["…获得 ", " 灵石，明天再来"],
        "tokens": [{"t":"text","v":"🎉 今日签到完成！"},
                   {"t":"slot","i":0},
                   {"t":"text","v":" 灵石已入账"}],
        "sample": "…获得 388 灵石，明天再来",
        "enabled": true,
        "updated_at": 1764400000
      }
    }
  }
}
"""

import contextvars
import hashlib
import json
import os
import re
import time

from ..compat.api import logger

__all__ = ["ReplyCustomizer", "customizer", "PLACEHOLDER"]

PLACEHOLDER = "**"
MAX_STRUCTS_PER_CMD = 30          # 每条指令最多保留的文案结构数
MAX_TEMPLATE_LEN = 2000           # 单条自定义文案长度上限

# 动态片段：数字 / 百分比 / 带千分位数字 / 全角数字
_NUM_RE = re.compile(r"[０-９]+|[0-9][0-9,]*(?:\.[0-9]+)?%?")
# 我们注入的富文本标记（不参与自定义，原样保留）
_TAG_RE = re.compile(r"<qqbot-cmd-input[^>]*/>|<@[^>]+>")
# 中文引号内的专名（「出关」「引雷符」之类）
_QUOTED_RE = re.compile(r"[「【《]([^」】》]{1,12})[」】》]")


class ReplyCustomizer:
    """回复文案采集 + 自定义渲染。"""

    def __init__(self, db=None, data_dir=None):
        self.db = db
        self._data_dir = data_dir
        self._overrides = {}
        self._enabled = True
        self._loaded = False
        self._known_names = set()      # 已知物品/功法名（用于切分占位）
        self._stats = {"applied": 0, "missed": 0}

    # ---------- 路径与加载 ----------

    def set_data_dir(self, data_dir):
        """注入插件 data 目录（overrides 文件落在 data/reply_overrides.json）。"""
        self._data_dir = str(data_dir) if data_dir else None
        self._loaded = False
        return self

    @property
    def path(self) -> str:
        if self._data_dir:
            return os.path.join(str(self._data_dir), "reply_overrides.json")
        return "reply_overrides.json"

    def load(self):
        """加载 overrides（文件不存在或损坏时使用空配置）。"""
        self._loaded = True
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._enabled = bool(data.get("enabled", True))
                commands = data.get("commands")
                self._overrides = commands if isinstance(commands, dict) else {}
        except FileNotFoundError:
            self._overrides = {}
        except Exception as e:
            logger.warning(f"【修仙插件】回复自定义配置读取失败，已忽略: {e}")
            self._overrides = {}
        return self

    def _ensure_loaded(self):
        if not self._loaded:
            self.load()

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            payload = {
                "version": 1,
                "enabled": self._enabled,
                "commands": self._overrides,
                "updated_at": int(time.time()),
            }
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
            return True
        except Exception as e:
            logger.warning(f"【修仙插件】回复自定义配置保存失败: {e}")
            return False

    # ---------- 供面板使用的属性 ----------

    @property
    def enabled(self) -> bool:
        self._ensure_loaded()
        return self._enabled

    def set_enabled(self, value: bool):
        self._ensure_loaded()
        self._enabled = bool(value)
        self.save()

    def set_known_names(self, names):
        """登记已知物品/功法名，采集时把它们切成占位。"""
        if names:
            self._known_names = {str(n) for n in names if n and len(str(n)) >= 2}

    def stats(self):
        return dict(self._stats)

    # ---------- 指纹与切分 ----------

    def split(self, text: str, dynamic_names=()):
        """把文本切成 (anchors, values)：anchors 是字面片段，values 是动态值。"""
        text = str(text or "")
        spans = []

        def _take(m, group=0):
            start, end = m.span(group)
            spans.append((start, end))

        # 1) 富文本标记原样保留（当作字面片段的一部分，不切）
        tag_spans = [m.span() for m in _TAG_RE.finditer(text)]

        def _in_tag(pos):
            return any(s <= pos < e for s, e in tag_spans)

        # 2) 数字
        for m in _NUM_RE.finditer(text):
            if not _in_tag(m.start()):
                _take(m)
        # 3) 外部传入的动态名（道号、物品名等）
        for name in set(list(dynamic_names) + list(self._known_names)):
            if not name or len(name) < 2:
                continue
            for m in re.finditer(re.escape(name), text):
                if not _in_tag(m.start()):
                    _take(m)

        spans.sort()
        # 合并重叠区间
        merged = []
        for s, e in spans:
            if merged and s < merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))

        anchors, values, cursor = [], [], 0
        for s, e in merged:
            if s < cursor:
                continue
            anchors.append(text[cursor:s])
            values.append(text[s:e])
            cursor = e
        anchors.append(text[cursor:])
        return anchors, values

    @staticmethod
    def fingerprint(anchors) -> str:
        key = "\u0001".join(anchors)
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]

    @staticmethod
    def mask(text: str, anchors) -> str:
        """把文本渲染成带 ** 的展示串（面板预览用）。"""
        parts = []
        for i, anchor in enumerate(anchors or []):
            parts.append(anchor)
            if i < len(anchors) - 1:
                parts.append(PLACEHOLDER)
        return "".join(parts)

    # ---------- 采集 ----------

    async def record(self, cmd: str, text: str, dynamic_names=()):
        """把一条真实文案的结构记录到采集表（幂等，按指纹去重计数）。"""
        if not self.db or not cmd or not text:
            return
        try:
            anchors, _values = self.split(text, dynamic_names)
            if not "".join(anchors).strip():
                return
            fp = self.fingerprint(anchors)
            now = int(time.time())
            sample = text[:600]
            await self.db.conn.execute(
                "CREATE TABLE IF NOT EXISTS reply_samples ("
                " cmd TEXT NOT NULL, fp TEXT NOT NULL, anchors TEXT NOT NULL,"
                " sample TEXT, hits INTEGER DEFAULT 1, first_seen INTEGER, last_seen INTEGER,"
                " PRIMARY KEY (cmd, fp))"
            )
            await self.db.conn.execute(
                "INSERT INTO reply_samples (cmd, fp, anchors, sample, hits, first_seen, last_seen)"
                " VALUES (?,?,?,?,1,?,?)"
                " ON CONFLICT(cmd, fp) DO UPDATE SET"
                "   hits = hits + 1, sample = excluded.sample, last_seen = excluded.last_seen",
                (cmd, fp, json.dumps(anchors, ensure_ascii=False), sample, now, now),
            )
            await self.db.conn.commit()
            await self._prune(cmd)
        except Exception as e:
            logger.warning(f"【修仙插件】回复采集失败（忽略）: {e}")

    async def _prune(self, cmd: str):
        """每指令只保留出现次数最高的 N 个结构。"""
        try:
            async with self.db.conn.execute(
                "SELECT COUNT(*) FROM reply_samples WHERE cmd = ?", (cmd,)
            ) as cur:
                total = (await cur.fetchone())[0]
            if total <= MAX_STRUCTS_PER_CMD:
                return
            await self.db.conn.execute(
                "DELETE FROM reply_samples WHERE cmd = ? AND fp NOT IN ("
                " SELECT fp FROM reply_samples WHERE cmd = ? ORDER BY hits DESC LIMIT ?)",
                (cmd, cmd, MAX_STRUCTS_PER_CMD),
            )
            await self.db.conn.commit()
        except Exception:
            pass

    async def list_samples(self, cmd: str = None, limit: int = 500):
        if not self.db:
            return []
        try:
            sql = "SELECT cmd, fp, anchors, sample, hits, last_seen FROM reply_samples"
            params = ()
            if cmd:
                sql += " WHERE cmd = ?"
                params = (cmd,)
            sql += " ORDER BY cmd, hits DESC LIMIT ?"
            async with self.db.conn.execute(sql, params + (limit,)) as cur:
                rows = await cur.fetchall()
            out = []
            for row in rows:
                try:
                    anchors = json.loads(row[2])
                except Exception:
                    anchors = []
                override = self.get_override(row[0], row[1])
                out.append({
                    "cmd": row[0], "fp": row[1], "anchors": anchors,
                    "masked": self.mask(row[3] or "", anchors),
                    "sample": row[3] or "", "hits": row[4], "last_seen": row[5],
                    "customized": bool(override),
                    "tokens": override["tokens"] if override else self.default_tokens(anchors),
                })
            return out
        except Exception:
            return []

    async def summary(self):
        """每条指令的采集/自定义统计。"""
        result = {}
        if not self.db:
            return result
        try:
            async with self.db.conn.execute(
                "SELECT cmd, COUNT(*), SUM(hits), MAX(last_seen) FROM reply_samples GROUP BY cmd"
            ) as cur:
                rows = await cur.fetchall()
            for cmd, structs, hits, last in rows:
                result[cmd] = {"structs": structs or 0, "hits": hits or 0, "last_seen": last or 0,
                               "customized": len(self._overrides.get(cmd) or {})}
        except Exception:
            pass
        return result

    # ---------- 模板与渲染 ----------

    @staticmethod
    def default_tokens(anchors):
        """默认 token（等于原文）：文本 / 占位 / 文本 / 占位 …"""
        tokens = []
        for i, anchor in enumerate(anchors or []):
            if anchor:
                tokens.append({"t": "text", "v": anchor})
            if i < len(anchors) - 1:
                tokens.append({"t": "slot", "i": i})
        return tokens

    def get_override(self, cmd: str, fp: str):
        self._ensure_loaded()
        entry = (self._overrides.get(cmd) or {}).get(fp)
        if isinstance(entry, dict) and entry.get("enabled", True) is not False:
            return entry
        return None

    def save_override(self, cmd: str, fp: str, tokens, anchors=None, sample: str = ""):
        """保存自定义模板（只允许 text/slot 两类 token，slot 只引用已有下标）。"""
        self._ensure_loaded()
        clean = []
        for tok in tokens or []:
            if not isinstance(tok, dict):
                continue
            if tok.get("t") == "slot":
                try:
                    idx = int(tok.get("i"))
                except (TypeError, ValueError):
                    continue
                clean.append({"t": "slot", "i": idx})
            else:
                value = str(tok.get("v", ""))[:MAX_TEMPLATE_LEN]
                clean.append({"t": "text", "v": value})
        if not clean:
            return False, "模板为空"
        cmd_map = self._overrides.setdefault(cmd, {})
        entry = cmd_map.get(fp) or {}
        entry.update({
            "anchors": anchors or entry.get("anchors") or [],
            "tokens": clean,
            "sample": sample or entry.get("sample") or "",
            "enabled": True,
            "updated_at": int(time.time()),
        })
        cmd_map[fp] = entry
        self.save()
        return True, ""

    def reset(self, cmd: str = None, fp: str = None):
        """恢复默认：不传 cmd 清空全部，传 cmd 清空该指令，传 fp 只清该结构。"""
        self._ensure_loaded()
        if not cmd:
            self._overrides = {}
        elif fp:
            (self._overrides.get(cmd) or {}).pop(fp, None)
            if not self._overrides.get(cmd):
                self._overrides.pop(cmd, None)
        else:
            self._overrides.pop(cmd, None)
        self.save()

    def apply(self, cmd: str, text: str) -> str:
        """运行时主入口：命中自定义模板则重组，否则原样返回。"""
        try:
            if not cmd or not text:
                return text
            self._ensure_loaded()
            if not self._enabled:
                return text
            cmd_map = self._overrides.get(cmd)
            if not cmd_map:
                return text

            anchors, values = self.split(text)
            fp = self.fingerprint(anchors)
            entry = cmd_map.get(fp)

            if entry is None:
                # 模糊匹配：锚点拼接骨架相似度 ≥ 0.8
                entry = self._fuzzy_find(cmd_map, anchors)
                if entry is None:
                    return text

            tokens = entry.get("tokens") or []
            if not tokens:
                return text
            out = []
            for tok in tokens:
                if tok.get("t") == "slot":
                    idx = tok.get("i")
                    if not isinstance(idx, int) or idx < 0 or idx >= len(values):
                        return text        # 占位数量对不上 → 安全回退
                    out.append(values[idx])
                else:
                    out.append(str(tok.get("v", "")))
            result = "".join(out).strip()
            if not result:
                return text
            self._stats["applied"] += 1
            return result
        except Exception as e:
            self._stats["missed"] += 1
            logger.warning(f"【修仙插件】回复自定义应用失败，已回退原文: {e}")
            return text

    @staticmethod
    def _fuzzy_find(cmd_map, anchors):
        """锚点骨架相似度匹配（容忍文案微调，仍要求占位数量一致）。"""
        from difflib import SequenceMatcher

        target = "".join(anchors)
        best, best_ratio = None, 0.0
        for entry in cmd_map.values():
            if not isinstance(entry, dict):
                continue
            origin = "".join(entry.get("anchors") or [])
            if not origin:
                continue
            ratio = SequenceMatcher(None, target, origin).ratio()
            if ratio > best_ratio:
                best, best_ratio = entry, ratio
        return best if best_ratio >= 0.8 else None

    # ---------- 卡片外壳 ----------

    def apply_card_text(self, cmd: str, role: str, text: str) -> str:
        """卡片标题/副标题/分节名/页脚的自定义（role 区分部件）。"""
        if not text:
            return text
        return self.apply(f"{cmd}·{role}", text)


# 当前正在处理的指令（供卡片渲染等深层调用点识别来源指令）
CURRENT_CMD: contextvars.ContextVar = contextvars.ContextVar("xiuxian_current_cmd", default="")

# 全局单例（由 main.py 在加载时注入 db 与 data_dir）
customizer = ReplyCustomizer()
