# 模拟修仙（ElainaBot v2 迁移版）

自 [astrbot_plugin_xiuxian_promax](https://github.com/uuapi/astrbot_plugin_xiuxian_promax) 完整迁移至 [ElainaBot_v2](https://github.com/ElainaCore/ElainaBot_v2) 框架的文字修仙放置游戏插件。

- **版本**：v3.55.1
- **规模**：274 条指令 · 87 个玩法管理器 · 31 个指令处理器
- **许可证**：AGPL-3.0

> 👉 **新玩家请先看 [新手教程.md](新手教程.md)** —— 从创建角色、职业选择、闭关突破，到每日清单、避坑问答与指令速查，一篇看完就能上手。

## 管理后台（Web 面板）

重载插件后，Web 面板侧栏会出现两个页面：

| 页面 | 能做什么 |
|---|---|
| **模拟修仙**（配置） | 原版 `_conf_schema.json` 全量配置，14 组 79 项图形化编辑，保存即写入 `data/config.yaml` 并自动重载 |
| **修仙 · 宗门管理** | 全部宗门列表与详情；宗门名/宗主/规模/资金/资材/洞天/炼丹房/加成/buildings 全部可改；宗主转移自动同步成员职位；支持新建宗门、拉人入宗、改职位、移出成员、解散宗门 |
| **修仙 · 数据表** | 28 张数据表通用浏览与编辑（商店、秘境、世界Boss、悬赏、拍卖、灵眼、银行、灵兽…），任意行可改/删/新增，列名与主键自动识别 |
| **修仙 · 回复文案** | 所有指令触发的回复都可自定义：运行时自动采集文案结构，数值/名称自动变成不可编辑的 `**`；支持单条/单指令/全部一键恢复默认、全局开关、导入导出 |
| **修仙 · 玩家管理** | 查看全部玩家（搜索/排序/筛选/分页）、查看全部 54 个字段、直接改字段、发灵石/修为、设境界、改名、发称号、封禁/解封、重置状态、删除角色；**完整资产面板**：储物戒物品/丹药/功法/装备槽/永久加成 JSON/灵兽/灵田/洞天/银行全部可视可增删改，物品名带 1500+ 条目录自动补全 |

玩家管理页的接口都在 `/api/ext/xiuxian/` 下，默认复用面板登录鉴权；可改字段有白名单校验，非白名单列一律拒绝。

**身份标识**：全服一律使用玩家创建角色时自取的道号（`players.user_name`）——
排行榜、宗门、卡片标题、赠予、悬赏、红包等所有展示位都不再出现 QQ 昵称或 openid。

## v7.4 玩法与经济大改

一次系统性重做，细节见 [docs/数值调整-v7.4.md](docs/数值调整-v7.4.md)：

- **历练**：60 条路线时长压到 **10–25 分钟**、**取消休整**；奖励按境界放大
  （L15 单次约 13 万、L21 约 405 万、L30 约 2137 万修为）。
- **秘境**：**每两个大境界一档共 6 档**（玄冰地宫 L10 筑基·金丹 → 混元道场 L34），
  不再有筑基以下秘境；时长 20–30 分钟；**每日次数默认无限**（`RIFT_CONFIG.DAILY_EXPLORES=0`）。
- **悬赏令**：难度扩到 6 档绑境界，奖励 = **当前境界突破进度的 15%~50%**（步数多可翻倍），
  高境界只发高档委托；模板带 `min_level` 过滤，不会派到做不了的活。
- **每日任务**：天阶删除「弑神之战」，改为「秘境登峰」；本次更新**全员任务重置**
  （已完成未领的先补发奖励）。`explore_rift` 类任务按秘境门槛过滤。
- **世界 Boss**：**常驻**（击杀即刷、无次数上限），每日挑战次数可配
  （`WORLD_BOSS_CONFIG.DAILY_ATTACKS`，默认 3，0=不限）。
- **炼丹**：缺料**自动按市价 +20% 代购**（`VALUES.ALCHEMY_AUTO_BUY`），灵石不够给明细且零扣除。
- **灵田**：**万物可种**（174 种材料）+ **种子商店** `/种子商店` `/买种子`（种子 = 材料本体，+15%）。
- **价格**：全局曲线压缩 `1000×(p/1000)^0.6`（100 亿 → 1585 万）；**云游商人**改按物品真实价打折。
- **丹药**：境界倍率 `1 + 0.1×(丹药境界 − 自己境界)`；**取消服用/购买境界限制**；
  **取消 30% 属性上限**（`VALUES.PILL_ATTR_CAP=0`）。
- **丹阁**：不再上架已过境界、用不上的破境丹。
- **灵兽**：3 个栏位 `/灵兽换养`（进度保留）、`/一键喂养灵兽`（喂到升级）、
  `/灵兽转移等级`（每日 1 次把等级搬过去）；**喂养不再扣修为**，灵石降为 `等级×300`。
- **洞天**：`/一键升级洞天` 一次升到满级。
- **天骄榜**：改为「**总修为增量**」（丹药/签到/任务/悬赏/镇妖塔/Boss/灵田全算）。
- **切磋/决斗**：回合上限 60（旧 5），**战报只给结果**（回合数 + 胜负 + 残余血量）。
- **Bug 修复**：`/夺宝` 抢新刷的宝物必成功（CAS 期望旧值修好）；`/镇妖塔扫荡` 每日重置
  （计数键补日期）；迁移 v30/v31 幂等自愈（新库/老库/坏库都收敛）。

配置新增：`VALUES.COMBAT_PVP_MAX_ROUNDS / PILL_REALM_STEP / PILL_REALM_MIN_MULT /
PILL_REALM_MAX_MULT / PILL_ATTR_CAP / PET_FEED_GOLD_PER_LEVEL / ALCHEMY_AUTO_BUY /
ALCHEMY_AUTO_BUY_MARKUP`、`WORLD_BOSS_CONFIG`、`RIFT_CONFIG`、`PET_CONFIG`、`FARM_CONFIG`。

## 交互样式（v3.55.4）

回复遵循 ElainaBot 的原生 Markdown 能力：

- **@ 触发者**：群聊回复首条文本前自动带上 `<@openid>`，@ 到发指令的道友
- **可点击指令**：正文里的 `/指令` 自动转成 `<qqbot-cmd-input>` 蓝字标签，点一下就发出该指令
- **快捷按钮**：常用指令（帮助/签到/闭关/我的信息/任务榜/丹阁/银行/宗门…）附带底部键盘按钮，点击即执行
- **卡片也走 Markdown**：图片卡片通过 `sender.upload_media_image()` 上传为 QQ 素材，
  以 `msg_type=2` 的 Markdown 消息发出（`<@用户>` + `![卡片](qqbot-media://…)` + 按钮），
  因此**卡片类指令同样能 @ 到触发者并带按钮**；素材按卡片内容缓存复用，上传失败自动回退富媒体

纯文本模式（机器人配置 `message.use_markdown: false`）下自动降级为 `@道号` + 原始指令文本。

### 状态感知的「结束状态」按钮（v7.0）

玩家处于**闭关 / 历练 / 秘境 / 宗门任务 / 押镖**时，回复的按钮**第一行**自动变成结束该状态的指令
（`出关` / `完成历练` / `提前退出` / `完成秘境探索` / `退出秘境` / `完成宗门任务` / `完成押镖` / `放弃押镖`），
按 `scheduled_time` 判断是否到点来切换主按钮（蓝底高亮），正文另补一行剩余时间提示；
被拦下的指令也会动态列出当前可用的结束指令与剩余时间。空闲玩家按钮与旧版完全一致，
可在配置页 `INTERACTION.STATE_EXIT_BUTTON` 整体关闭。逻辑在 `managers/state_actions.py`。

### 所有排行榜最底部「我的排名」（v7.1）

16 个榜单（境界/战力/灵石/宗门/存款/贡献排行、功德榜、气运榜、师德榜、镇妖塔榜、天梯榜、
宗门捐献榜、宗门协作榜、心魔榜、天骄榜、传承排行）在**最底部**给出玩家自己的名次：

```
🙋 我的排名：第 7 名 / 共 128 人（修为 50,000）
```

卡片模式下这一行作为卡面最后一个分节「我的位置」；未上榜也会给出 `未上榜（存款 0 灵石）` 之类的说明。
榜上前 10 与「我的排名」共用同一份全量排序（`RankingManager._rank_entries`），名次不会打架。
排版工具在 `managers/self_rank.py`。

## 安装

将本目录作为「包式插件」放入 ElainaBot 的 `plugins/` 下：

```text
ElainaBot_v2/
└── plugins/
    └── elainabot_xiuxian/      # 本目录（main.py 为唯一入口）
        ├── main.py
        ├── astrbot/            # 兼容适配层（shim）
        ├── core/ managers/ data/ handlers/ utils/
        ├── config/ resources/
        ├── models.py models_extended.py config_manager.py
        └── requirements.txt
```

依赖会自动安装（`aiosqlite`、`Pillow`）。启动后在群/私聊发送 `/我要修仙` 即可创建角色。

## 迁移策略

采用**适配层 Shim**：把 ElainaBot 的 `Event`/配置/生命周期包装为 AstrBot 兼容 API，使约 4 万行游戏逻辑（`core/`、`managers/`、`data/`、`handlers/`）**零改动复用**。

| 原 AstrBot API | 迁移后（`astrbot/` shim） |
|:---|:---|
| `Star` / `Context` / `StarTools` | `astrbot/api/star.py`（透明基类 + 数据目录 + 广播） |
| `AstrBotConfig` | `astrbot/api/__init__.py`（dict 语义，底层 YAML） |
| `AstrMessageEvent` / `filter` / `MessageChain` | `astrbot/api/event.py`（事件包装 + 指令注册表） |
| `At` / `Plain` | `astrbot/api/all.py` |

### 关键改动点

1. **导入改写**：`from astrbot.api import ...`（绝对）→ `from .astrbot.api import ...` / `from ..astrbot.api import ...`（相对，随插件自包含，避免与 ElainaBot 自带的 `core` 冲突）。共 89 个文件。
2. **指令注册**：`@filter.command("指令","描述")` 由 shim 记录到注册表，`main.py` 底部统一转为 `@handler(regex, name=, desc=, ignore_at_check=True)`。
3. **生命周期**：`initialize()` → `@on_load`，`terminate()` → `@on_unload`。
4. **配置**：AstrBot JSON 配置 → `ctx.ensure_config()` 读取 `data/config.yaml`（仅第一层键，业务代码用内置默认值兜底）。

## 已接线能力

| 项 | 位置 | 实现 |
|:---|:---|:---|
| 图片卡片发送 | `main.py::_send_image` | 本地路径读 bytes → `event.reply_image(data, "修仙面板")` |
| 全服广播（主动群消息） | `astrbot/api/star.py::Context.send_message` | `get_app().get_bot(appid).sender.send_to_group(group_id, text)`，AppID 由指令入口回填 |

## 配置

插件启动后在 `data/config.yaml` 生成配置，顶层键与默认值（可留空走默认）：

```yaml
FILES: { DATABASE_FILE: "" }            # 数据库文件名
ACCESS_CONTROL: { WHITELIST_GROUPS: [], BOSS_ADMINS: [] }
IMAGE_CARDS: { ENABLED: true }          # 可补充 CARD_* 项开关
VALUES:
  INITIAL_GOLD: 100
  BASE_EXP_PER_MINUTE: 100
  CHECK_IN_GOLD_MIN: 100
  CHECK_IN_GOLD_MAX: 800
  BREAKTHROUGH_DEATH_PROBABILITY: [0.01, 0.1]
SPIRIT_ROOT_SPEEDS:                     # 16 项灵根速度倍率
  PSEUDO_ROOT_SPEED: 1.0
  # QUAD/TRI/DUAL/WUXING/THUNDER/ICE/WIND/DARK/LIGHT/
  # HEAVENLY/YIN_YANG/FUSION/CHAOS/INNATE_BODY/DIVINE_BODY
SPIRIT_ROOT_WEIGHTS:                    # 10 池抽取权重
  PSEUDO_ROOT_WEIGHT: 1
  QUAD_ROOT_WEIGHT: 10
  TRI_ROOT_WEIGHT: 30
  DUAL_ROOT_WEIGHT: 100
  WUXING_ROOT_WEIGHT: 200
  VARIANT_ROOT_WEIGHT: 20
  HEAVENLY_ROOT_WEIGHT: 5
  LEGENDARY_ROOT_WEIGHT: 2
  MYTHIC_ROOT_WEIGHT: 1
  DIVINE_BODY_WEIGHT: 1
PILL_CODEX: {}                           # TIER_REWARDS
BANK: {}                                 # 银行利率/贷款
SHOP_REFRESH_HOURS: 6
```

> 完整配置项（图片卡片 21 项、镇妖塔、除妖、天劫、贡献商店等）可参照原 AstrBot WebUI 继续补全。

## 测试

迁移了原 11 个测试文件（`tests/`），`python3 -m unittest discover -s tests` 共 **226 项全部通过**。

## 目录结构

```
elainabot_xiuxian/
├── main.py               # 入口：XiuXianPlugin 类 + ElainaBot 引导
├── __init__.py
├── astrbot/              # ★ 兼容适配层（本迁移新增）
│   ├── __init__.py
│   └── api/  (__init__ / star / event / all)
├── core/                 # 基础数值系统（6 Manager）
├── managers/             # 玩法系统（87 Manager）
├── handlers/             # 指令处理器（31 Handler）
├── data/                 # 数据层（CRUD + 迁移 + 原子原语）
├── utils/                # 图片渲染 / 配置加载
├── config/               # 游戏数值 JSON（17 文件）
├── resources/            # 字体 + 背景图
├── models.py / models_extended.py / config_manager.py
└── requirements.txt
```

## 物品查询（独立网页）

仓库根目录的 **`物品查询.html`** 是一个零依赖的离线物品查询器：

- 把 `items.json` 放在与本页面**同一个文件夹**，用浏览器打开即可（也可点「选择 items.json」手动导入）
- 支持按名称/效果搜索、按类型/阶位筛选、按价格/阶位排序
- 内置**详细玩法速查**：物品两大存放处、所有获取渠道、各类型用法、储物戒指令表、常见疑问

> 若浏览器拦截本地文件读取（file:// 的 fetch 限制），用 `python3 -m http.server` 起个本地服务再打开即可。

## 储物戒 / 丹药机制（v3.56.1 修正）

| 问题 | 现象 | 现在 |
|---|---|---|
| 取出即销毁 | `/取出` 后物品凭空消失（储物戒 v6.20 起无限空间，无处可放） | 丹药 `取出` → 进丹药背包；其它物品**不再删除**，提示直接 `/装备` 使用 |
| 无法放入 | 没有入库指令 | 新增 `/放入 <装备名>`（卸下并存回储物戒） |
| 丹药明明有却服不了 | 掉落/奖励的丹药曾被储物戒拒收后丢弃；历史数据里丹药躺在储物戒 | `store_item` 把丹药**自动存入丹药背包**；`/服用丹药` 会自动从储物戒取 1 颗兜底 |
| 买到"假丹药" | 百宝阁把 items.json 里 452 条丹药也上架，部分无药力 | 百宝阁不再上架丹药（统一由丹阁出售），服用无药力丹药有明确提示 |
| 容量误导 | 面板显示「12/20 格」但实际无限 | 统一显示为「空间：无限」 |

## 数值与体验修正（v3.56.3）

依据玩家群反馈（A-雪子闲聊）排查并修复：

| 问题 | 修复 |
|---|---|
| 突破失败直接陨落，半天修为清零 | **每日护道**：默认每天 1 次免死，致死时改为重伤（修为 -10%、气血 20%、**不掉装备不删号**）；`/突破信息` 显示剩余次数；可配 `VALUES.BREAKTHROUGH_DEATH_SHIELD(_TIMES)` |
| 丹阁刷一堆买不起也用不了的高阶丹 | **按玩家个人境界各自刷新货架**（`pill_pavilion#uid`）；分档保底 + 加权随机；周期内只补库存不换品类 |
| 天阶 BOSS 任务随机到就一天做不了 | 任务池按**当前可完成性**过滤（无存活世界 Boss 时不出「弑神之战」），不足时自动补位 |
| 切磋/决斗冷却太长 | 切磋 60s→**30s**、决斗 300s→**180s**（`VALUES.COMBAT_*_COOLDOWN` 可配）；天阶「斗法名家」3 场→**2 场** |
| 修为丹标称 120 万实得 20 万 | 衰减由「每级 -15% 无上限」改为「每级 -5%、**2 倍封顶**」；`/丹药信息` 直接显示**你的境界实得** |
| 能炼的丹药太少（只有 6 个配方） | 配方 6 → **31 个**，覆盖全部 30 种修为丹，丹炉等级 0~17；丹劫与引雷符在高阶炼丹中真正生效 |
| 云游商人每天就那几样 | 池子 10 → **30 件**、每次 3 → **5 件**、按玩家身家/境界过滤 |
| 黑市买到假货还扣气血 | 假货 3/10 → **1/10**、惩罚改为退还九成货款（不再掉血）、每日上架 3 → **5 件**、货品统一（面板与购买同一批） |
