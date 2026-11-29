# ElainaBot v2 适配修复说明（xiuxian-promax-elaina v3.55.1）

排查日期：2026-11-29　　目标框架：ElainaCore/ElainaBot_v2（main）

## 一、你遇到的报错与根因

```
[web:plugin_mgr]插件 enable [xiuxian-promax-elaina-main/main] 失败:
cannot import name 'DataBase' from 'plugins.xiuxian-promax-elaina-main.data' (unknown location)
```

`(unknown location)` 是关键线索：`plugins.<插件名>.data` 这个模块**没有 `__file__`**，
说明它是个"空壳包"，`data/__init__.py` 从未被执行过。

根因在框架侧 `core/plugin/_loader.py::_import_plugin()`：

```python
with os.scandir(plugin_dir) as it:
    for e in it:
        if e.is_dir() and not e.name.startswith(('_', '.')):
            sub = cls._register_pkg(f'{mod_name}.{e.name}', e.path)   # ← loader=None 的虚拟包
            setattr(pkg, e.name, sub)
```

框架会把插件根目录下的**每个子目录**都预先注册成一个 `ModuleSpec(loader=None)` 的虚拟包塞进
`sys.modules`。这是为框架自身的"命名空间式子包"（如 `plugins/system/app/`，目录里没有
`__init__.py`，靠这个机制才可导入）准备的。

但当插件子目录里**有** `__init__.py` 时，这个预注册就会遮蔽真实子包：
`from .data import DataBase` 命中 `sys.modules` 里的空壳对象 → `__init__.py` 不执行 →
`DataBase` 不存在 → ImportError。

本插件的 `data/`、`handlers/`、`managers/`、`core/`、`utils/` 都是这种"有 `__init__.py`"的
真实子包，所以一路都会炸，`data` 只是第一个被 import 的。

> 已用框架真实的 `PluginManager` 在本地 1:1 复现该报错（同一条 message）。

## 二、修复清单（5 处，全部在插件侧，不动框架）

| # | 文件 | 问题 | 修复 |
|---|---|---|---|
| 1 | `main.py`（文件头） | 框架虚拟预注册遮蔽真实子包，入口 import 即失败 | 新增 `_release_virtual_subpackages()`，在入口最顶部把这些"有 `__init__.py` 但未真实加载"的空壳包从 `sys.modules` 摘掉，交还给正常 PathFinder；无 `__init__.py` 的目录保持不动（不破坏框架原生风格） |
| 2 | `compat/api/star.py` | `StarTools.get_data_dir()` 调 `ctx.get_data_path()` **少传必填参数**，必然 TypeError 后被 except 吞掉，退化成 `Path.cwd()/"data"` → 数据库被写到**框架根目录** `data/`，不在插件自己的 `data/` | 优先取 `ctx.data_dir`，兜底按本文件位置推导 `插件根/data`，去掉 cwd 兜底 |
| 3 | `compat/api/event.py` | `MessageEvent` 缺 `get_sender_name()` / `get_plain_text()` / `get_self_id()` / `message_str`，`__getattr__` 透传到底层 Event 后抛 AttributeError → 「我的信息」「我的装备」「丹药背包」「储物戒」等卡片指令**整体异常、零回复** | 补齐这 4 个 AstrBot 兼容成员（昵称取 `member_nickname > username > openid`，self_id 用 appid 兜底） |
| 4 | `compat/api/event.py` | `event.mentions` 在 ElainaBot 里是 **dict 列表**（`{id, is_you, bot, scope}`），旧代码只用 `getattr` 读对象属性 → 永远取不到 → `At` 组件为空 → 所有 @ 目标功能（切磋/决斗/踢人/传位/双修/劫镖…）失效 | `_mention_uid()` 同时支持 dict 与对象，并跳过 `is_you=True`（@机器人自己）的项 |
| 5 | `managers/game_store.py` + `main.py` | `note_call()` 里 `syscfg_adjust_number()` 是协程却**没 await**，每条指令都触发 `RuntimeWarning: coroutine ... was never awaited`，且参与度埋点从未入库 | `note_call` 改为 `async` 并 `await`，`require_whitelist` 装饰器里同步 `await` |

## 三、验证结果（本机、真实框架 PluginManager）

| 项目 | 结果 |
|---|---|
| 插件加载 | ✅ 272 个处理器全部注册，`__plugin_meta__` 正常解析，`on_load` 执行成功（DB 迁移至 v29） |
| 指令冒烟 | ✅ 全 272 条指令逐条分发：**0 个异常**，267 条即时回复（其余 5 条为图片卡片渲染，加长等待后确认正常） |
| 图片卡片 | ✅ 正常出图（「我的信息」214 KB /「丹阁」296 KB /「成就」537 KB PNG） |
| @ 目标解析 | ✅ `切磋 @某人` 正确识别到对方 ID |
| 白名单 | ✅ 配了 `WHITELIST_GROUPS` 后非白名单群收到拒绝提示 |
| 热重载 / 卸载 | ✅ 连续 `reload` 两次正常；`unload` 后后台任务 9 → 1，无泄漏 |
| 插件自带单测 | ✅ 226 passed |
| RuntimeWarning | ✅ 0（未 await 的协程已修） |
| 数据库落点 | ✅ `plugins/<插件目录>/data/xiuxian_data_lite.db`（不再污染框架根 `data/`） |
| 目录名带连字符 | ✅ `xiuxian-promax-elaina-main`（你现在的 zip 解压名）与 `elainabot_xiuxian` 两种目录名都能正常加载 |

## 四、部署步骤

1. 用本次修复后的插件目录替换服务器上的 `plugins/xiuxian-promax-elaina-main/`。
2. 建议顺手把目录改名为 `elainabot_xiuxian`（插件自带测试是按这个包名写的；两种名字都能跑，但改名后单测可直接跑）。
3. 删掉框架根目录下被旧版本写歪的 `data/xiuxian_data_lite.db*`（如果存在），让数据库重建到插件目录里。
4. 在 Web 面板点「启用/重载」，或用指令重载。日志里应看到：
   ```
   【修仙插件】已注册 272 条指令到 ElainaBot
   【修仙插件】XiuXianPlugin 初始化完成，数据库路径: .../plugins/<插件>/data/xiuxian_data_lite.db
   大型插件加载完成 (272 个处理器, ...)
   ```

### 注意
- `data/config.yaml` 是在**插件被导入时**读取的，改完配置需要**重载插件**才生效（框架的文件监视器只监视 `.py`）。
- 数据库文件与源码同在 `data/` 目录下；框架监视器只看 `.py`，不会因为写库触发反复热重载，可放心。

## 五、给框架的补丁建议（可选，能一次性救掉所有同类插件）

框架的问题本身值得上游修：`_import_plugin()` 遇到**含 `__init__.py` 的子目录**时不应当预注册。

```diff
--- a/core/plugin/_loader.py
+++ b/core/plugin/_loader.py
@@ class _LoaderMixin
         with os.scandir(plugin_dir) as it:
             for e in it:
                 if e.is_dir() and not e.name.startswith(('_', '.')):
+                    # 含 __init__.py 的是真实子包，交给正常导入，否则会遮蔽其 __init__.py
+                    if os.path.isfile(os.path.join(e.path, '__init__.py')):
+                        continue
                     sub = cls._register_pkg(f'{mod_name}.{e.name}', e.path)
                     setattr(pkg, e.name, sub)
                     subs.append((e.name, sub))
```

插件侧的 `_release_virtual_subpackages()` 只在这种空壳包存在时才动手，框架修好后它会自动变成空操作，
两者可以共存，不会冲突。

---

# 补丁二：补回图形化配置页 + 恢复丢失的 7 组配置（v3.55.2）

## 一、原版有什么、迁移版丢了什么

原版 AstrBot 插件根目录有 `_conf_schema.json`，AstrBot WebUI 据此**自动生成配置页**——共 **14 组 79 项**，
每组带 emoji 标题、逐项带说明。迁移到 ElainaBot 时：

- `_conf_schema.json` 没搬过来，配置改成手写 `data/config.yaml`；
- 只搬了 7 组（`FILES` `ACCESS_CONTROL` `IMAGE_CARDS` `VALUES` `SPIRIT_ROOT_SPEEDS` `SPIRIT_ROOT_WEIGHTS` `PILL_CODEX`），
  另加了 `BANK`、`SHOP_REFRESH_HOURS`；**丢了 7 组**：`TOWER_CONFIG` `HUNT_CONFIG` `TRIBULATION_CONFIG`
  `SECT_SHOP_CONFIG` `BESTIARY_CONFIG` `RED_PACKET_CONFIG` `ROOT_GRADE_CONFIG`；
- 丢的那 7 组对应的玩法**功能都在跑，但数值被写死**成了类常量（例如 `TowerManager.DAILY_CHALLENGES = 3`），
  改配置不会有任何效果；
- `SPIRIT_ROOT_SPEEDS` 更严重：迁移版把它写成了**全 1.0**，等于抹平了 16 种灵根的修炼速度差异
  （原版默认是 0.5 ～ 2.5 的梯度）；
- `SectShopManager`（宗门贡献商店）被实例化，但 `/贡献商店`、`/贡献兑换` **指令从未注册**，帮助文本里却列着。

## 二、这次做了什么

| # | 内容 | 文件 |
|---|---|---|
| 1 | 原版 schema 原样搬回插件根目录，作为配置的唯一事实来源（分组 / 类型 / 默认值 / 说明文案） | `_conf_schema.json`（新增） |
| 2 | 配置加载改为「schema 默认值 + YAML 覆盖」的**递归合并**，并把缺失项**回写**进 `data/config.yaml`（`ensure_config` 只补第一层键，不够用）；顺带迁移历史键 `SHOP_REFRESH_HOURS → VALUES.PAVILION_REFRESH_HOURS` | `main.py` |
| 3 | 新增 Web 配置页：面板侧栏出现「模拟修仙」，14 组 79 项全部可改，带搜索、分组折叠、类型化控件（开关/数字/JSON 数组）、恢复默认值、`保存 → 自动重载插件` | `resources/config_panel.html`（新增）、`main.py` |
| 4 | 新增两个接口：`GET/POST /api/ext/xiuxian/config`（默认带面板登录鉴权），保存时按 schema 归类型、**保留配置里的自定义键** | `main.py` |
| 5 | 把丢失的 7 组配置**真正接回代码**，去掉写死的类常量 | 见下表 |
| 6 | 补回 `/贡献商店`、`/贡献兑换 <编号>` 两条指令（受 `SECT_SHOP_CONFIG.ENABLED` 控制） | `main.py`、`managers/sect_shop_manager.py` |
| 7 | 新增配置读取小工具，统一做类型兜底 | `utils/conf.py`（新增） |

### 各配置组的接线位置

| 配置组 | 原来 | 现在 |
|---|---|---|
| `TOWER_CONFIG`（每日挑战/扫荡次数、扫荡收益） | 类常量 3 / 2 / 0.6 | `TowerManager.__init__` 读配置，面板文案里的「60%」也改为动态 |
| `HUNT_CONFIG`（每日除妖次数、碎片掉落率） | 常量 5 / 0.15 | `HuntManager` / `TreasureMapManager` 读配置 |
| `TRIBULATION_CONFIG`（触发境界、基础存活率、护体符加成、淬体奖励、失败修为损失） | 全部字面量 | `BreakthroughManager._tribulation` 与触发点读配置 |
| `BESTIARY_CONFIG.COMPLETION_REWARD` | 常量 20000 | `HuntManager.BESTIARY_REWARD` 读配置 |
| `RED_PACKET_CONFIG`（上限/份数/有效期） | 常量 | `RedPacketManager` 读配置 |
| `ROOT_GRADE_CONFIG.COST_BASE` | 常量 50000 | `RootGradeManager` 读配置 |
| `SECT_SHOP_CONFIG.ENABLED` | 无此开关 | `SectShopManager.enabled`，两个新指令据此拦截 |
| `IMAGE_CARDS` 的 21 个 `CARD_*` | 只有 `ENABLED` | schema 全量下发，渲染器逐卡生效 |
| `VALUES.BANK_*` / `PAVILION_REFRESH_HOURS` | 部分缺失 | 由 schema 全量提供，银行/商店读取已对齐 |

## 三、验证结果

| 项目 | 结果 |
|---|---|
| 插件加载 | ✅ **274** 个处理器（272 + 新增 2 条商店指令），meta 正常 |
| 配置页注册 | ✅ 页面 `xiuxian-config` 注册成功，HTML 13 KB，卸载后自动注销 |
| 配置接口 | ✅ `GET` 返回 **14 组 / 79 项**；`POST` 保存成功并写入 `data/config.yaml`（116 行） |
| 配置生效 | ✅ 改完重载后：镇妖塔每日挑战 7、天劫基础存活率 0.7、除妖每日 9 次、图鉴奖励 8888、红包上限 55555、洗髓费用 12345、`CARD_RANK` 关闭、白名单生效 |
| 宗门贡献商店 | ✅ 建宗 → 面板 → 兑换（贡献原子扣除、物品入储物戒）→ 越界编号拦截 → `ENABLED=False` 拦截 |
| 指令冒烟 | ✅ 全 **274** 条指令 0 异常 |
| 插件单测 | ✅ **226 passed** |
| UI 验收 | ✅ 无头 Chrome 截图确认：分组折叠、搜索、开关、数字输入、JSON 数组编辑、底部保存条均正常渲染 |

## 四、配置页怎么用

1. 重载插件后，Web 面板侧栏出现「**模拟修仙**」。
2. 改完点右下角「**保存配置**」→ 自动写入 `data/config.yaml` 并重载插件生效（不用手动重启）。
3. 「**恢复默认值**」只填表单，仍需再点保存才落盘；「**仅重载插件**」用于放弃改动。

> 提示：`SPIRIT_ROOT_SPEEDS` 等数值组建议对照原版默认值检查一遍——迁移版此前把它们全写成了 1.0，
> 这次恢复成 schema 默认值后，16 种灵根的修炼速度差异才回来（0.5 伪灵根 ～ 2.5 先天道体）。

---

# 补丁三：修复「战力排行」等 12 条指令卡片正文是 Python 对象

## 一、症状

`/战力排行` 发出的卡片上只有一行：

```
<plugins.elainabot_xiuxian.compat.api.event._ImageResult object at 0x7f7fea449fd0>
```

## 二、根因

`main.py` 里有一层"把内部 handler 的多段输出聚合成一张卡片"的包装，写法是：

```python
buf = []
async for r in self.ranking_handlers.handle_rank_power(event):
    buf.append(self._res_text(r))          # ← 把结果对象转文本
async for r in self.send_text_card(event, "\n".join(buf), "rank", "⚔️ 战力排行", ...):
    yield r
```

而 `_res_text()` 只认两种东西：`str` 和 AstrBot 时代的 `MessageEventResult`（有 `.chain`）。
迁移到 ElainaBot 后，结果对象换成了 compat 层的 `_TextResult` / `_ImageResult`——
既不是 str 也没有 `.chain`，于是走到最后一句 `return str(r)`，
把 **Python 对象的 repr** 当成正文交给了卡片渲染器。

更糟的是：`RankingHandlers._rank_reply` 内部**已经**渲染好卡片并返回 `_ImageResult` 了，
外层又把这个图片结果对象当文本，再包一层卡片 —— 双重浪费，用户看到的全是乱码。

## 三、修复

1. **`_res_text()` 重写**：按 `kind` 精确取值（`text` 取 `.text`，`image` 返回空串），
   兼容保留 AstrBot 的 `.chain` 分支，**彻底删掉 `return str(r)` 这个兜底**（就是它漏的 repr）。
2. **新增 `_collect_card()`**：聚合内部结果时，
   - 内部已产出图片 → **直接透传**，不再二次包壳；
   - 否则把纯文本聚合成一张卡片，渲染失败照旧回退纯文本；
   - 只有一句报错（如「❌ 暂无宗门数据！」）→ 直接发文本，不浪费一张卡片。
3. **13 处包装函数**统一改用它：宗门列表、境界/战力/灵石/宗门/存款/贡献排行、
   秘境列表、银行信息、悬赏令、任务榜、天骄榜、悬赏行会。
4. 排行榜卡片的分节名从"标题重复"改成「全服榜单」，卡面不再出现两遍标题。

## 四、核查范围与结果

对全部 **274 条指令**做了内容级审计（不是只看有没有报错）：

- 拦截每张卡片渲染前的**入参文本**，检查是否有 repr / 空正文；
- 拦截每条指令最终发出的**文本与图片**；
- 捕获框架 `report_error` 吞掉的异常。

| 项目 | 修复前 | 修复后 |
|---|---|---|
| 卡片正文含对象 repr | **12 条** | 0 |
| 空卡片 | 0 | 0 |
| 零输出指令 | 0 | 0 |
| 异常 | 0 | 0 |
| 卡片内容正确 | — | ✅ 战力排行卡面：李四 2,550 / 张三 950 / 王五 850（状元/榜眼/探花） |

其他验证：插件单测 **226 passed**；`/宗门排行` 等空数据场景已回退为纯文本提示。

> 顺带确认：`财富排行` 这个名称并不存在，实际指令是 **`/灵石排行`**（帮助文本里也是这么写的），
> 之前排查时按"财富排行"分发自然无匹配，不是缺陷。

---

# 补丁四：出关提示改为「出关失败」并美化（闭关不足 1 分钟）

## 改动

原提示：`道友闭关时间不足1分钟，未获得修为。`
——读起来像"已经出关但没收益"，容易让人以为闭关被中断了。

改为明确表达"**出关失败、仍在闭关**"，并带上倒计时：

```
⏳【出关失败】
━━━━━━━━━━━━━━━
🧘 你还沉浸在闭关之中，道韵尚未凝练成形，无法破关而出。
⌛ 已闭关：2 秒
⏱️ 距可结算还差：58 秒
━━━━━━━━━━━━━━━
⚡ 闭关不足 1 分钟强行出关将一无所获，故此关紧闭。
💡 静心凝神，时辰到了再发「出关」即可。
```

顺带把入关提示也统一成同一套卡面风格，并**提前说明规则**（避免玩家踩坑）：

```
🧘【入定闭关】
━━━━━━━━━━━━━━━
你盘膝而坐，周天灵气缓缓汇入丹田……
⏳ 最短闭关 1 分钟方可结算修为，未满时无法出关。
💡 结束闭关请发送「出关」。
```

## 行为确认（实测）

| 场景 | 结果 |
|---|---|
| 闭关 2 秒后出关 | ✅ 出关失败，提示已闭关 2 秒 / 还差 58 秒；`state` 仍为「修炼中」，`cultivation_start_time` 未被清零，闭关计时**继续累计** |
| 紧接着再发一次出关 | ✅ 仍失败（3 秒 / 还差 57 秒），不会因反复点击而绕过限制 |
| 闭关满 1 分钟后出关 | ✅ 正常结算：显示闭关时长与所得修为，状态转为「空闲」 |
| 插件单测 | ✅ 226 passed |
| 全 274 条指令冒烟 | ✅ 无异常 |
