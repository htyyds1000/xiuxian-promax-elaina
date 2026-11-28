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
