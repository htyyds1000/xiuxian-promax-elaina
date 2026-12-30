import asyncio
import os as _os
import sys as _sys
import time
import random
import json
import re
from datetime import datetime
from functools import wraps
from pathlib import Path


def _release_virtual_subpackages():
    """解除 ElainaBot v2 加载器对"直属子目录"的虚拟预注册。

    框架的 core/plugin/_loader.py::_import_plugin 会把插件根目录下的每个子目录
    都用 importlib.machinery.ModuleSpec(mod_name, loader=None) 预注册进 sys.modules。
    这种"无 loader 的虚拟包"会遮蔽真实子包：`from .data import DataBase` 命中
    sys.modules 里的虚拟对象，__init__.py 从未执行，于是报
        ImportError: cannot import name 'DataBase' from 'plugins.<插件>.data' (unknown location)

    这里在入口最初把这些"有 __init__.py 但尚未真实加载"的虚拟子包从 sys.modules 摘掉，
    把导入交给正常的 PathFinder —— 之后相对导入会真正执行子包的 __init__.py。
    对没有 __init__.py 的目录（框架自身的命名空间子包风格）保持不动。
    """
    pkg_name = __package__
    if not pkg_name:
        return
    pkg = _sys.modules.get(pkg_name)
    if pkg is None:
        return
    base = _os.path.dirname(_os.path.abspath(__file__))
    try:
        entries = sorted(_os.listdir(base))
    except OSError:
        return
    for entry in entries:
        if entry.startswith(('_', '.')):
            continue
        sub_dir = _os.path.join(base, entry)
        if not _os.path.isdir(sub_dir):
            continue
        if not _os.path.isfile(_os.path.join(sub_dir, '__init__.py')):
            continue  # 无 __init__.py：沿用框架的命名空间虚拟包
        full = f'{pkg_name}.{entry}'
        mod = _sys.modules.get(full)
        if mod is None or getattr(mod, '__file__', None) is not None:
            continue  # 未注册或已真实加载
        _sys.modules.pop(full, None)
        if getattr(pkg, entry, None) is mod:
            try:
                delattr(pkg, entry)
            except AttributeError:
                pass


_release_virtual_subpackages()

from .compat.api import logger, PluginConfig
from .compat.api.star import Context, Star, StarTools
from .compat.api.event import MessageEvent, filter
from .data import DataBase, MigrationManager
from .config_manager import ConfigManager
from .handlers import (
    PlayerHandler, MiscHandler, EquipmentHandler, BreakthroughHandler,
    PillHandler, ShopHandler, StorageRingHandler,
    SectHandlers, CombatHandlers, RankingHandlers,
    RiftHandlers, AdventureHandlers, AlchemyHandlers, ImpartHandlers,
    NicknameHandler, BankHandlers, BountyHandlers, ImpartPkHandlers,
    BlessedLandHandlers, SpiritFarmHandlers, DualCultivationHandlers, SpiritEyeHandlers,
    DailyTaskHandlers, WorldBossHandlers, RobberyHandlers, ReincarnationHandlers,
    GambleHandlers, ForgeHandlers, DemonInvasionHandlers, PetHandlers,
    AuctionHandlers
)
from .managers import (
    CombatManager, SectManager, RiftManager,
    RankingManager, AdventureManager, AlchemyManager, ImpartManager,
    BankManager, BountyManager, ImpartPkManager,
    BlessedLandManager, SpiritFarmManager, DualCultivationManager, SpiritEyeManager,
    DailyTaskManager, WorldBossManager, RobberyManager, ReincarnationManager,
    TutorialManager, GambleManager, ForgeManager, DemonInvasionManager, PetManager,
    AuctionManager, EscortManager, EncounterManager, LifeSkillManager, CalamityManager
)
from .models_extended import UserStatus
from .managers import state_actions as _state_actions
from .managers.gold_guard import GoldGuard as _GoldGuard

def require_whitelist(func):
    """装饰器：检查群聊白名单权限 + 强制指令前缀（/ 或 #）+ 指令参与度埋点"""
    @wraps(func)
    async def wrapper(self, event: MessageEvent, *args, **kwargs):
        if not self._check_access(event):
            await self._send_access_denied_message(event)
            return
        # v3.25.1 封禁全覆盖：所有走装饰器的指令统一拦截（管理员豁免）
        try:
            uid = str(event.get_sender_id())
            if uid not in getattr(self, "boss_admins", []) and await self.db.ext.get_system_config(f"admin_ban_{uid}") == "1":
                yield event.plain_result("⛔ 你的账号已被天道封禁，如有异议请联系管理员。")
                return
        except Exception:
            pass
        # v3.24.0 参与度埋点（v3.25.3 修复：main.py 是顶层模块，`..` 相对导入越界，改 `.managers`）
        try:
            from .managers.game_store import GameStore
            await GameStore(self.db).note_call(getattr(func, "_cmd_label", None) or func.__name__)
        except Exception:
            pass
        async for result in func(self, event, *args, **kwargs):
            yield result
    return wrapper




# 指令定义
CMD_HELP = "修仙帮助"
CMD_START_XIUXIAN = "我要修仙"
CMD_PLAYER_INFO = "我的信息"
CMD_START_CULTIVATION = "闭关"
CMD_END_CULTIVATION = "出关"
CMD_CHECK_IN = "签到"
CMD_SHOW_EQUIPMENT = "我的装备"
CMD_EQUIP_ITEM = "装备"
CMD_UNEQUIP_ITEM = "卸下"
CMD_BREAKTHROUGH = "突破"
CMD_BREAKTHROUGH_INFO = "突破信息"
CMD_USE_PILL = "服用丹药"
CMD_SHOW_PILLS = "丹药背包"
CMD_PILL_INFO = "丹药信息"
CMD_PILL_PAVILION = "丹阁"
CMD_WEAPON_PAVILION = "器阁"
CMD_TREASURE_PAVILION = "百宝阁"
CMD_ITEM_INFO = "物品信息"
CMD_BUY = "购买"
CMD_STORAGE_RING = "储物戒"
CMD_RETRIEVE_ITEM = "取出"
CMD_UPGRADE_RING = "更换储物戒"
CMD_DISCARD_ITEM = "丢弃"
CMD_GIFT_ITEM = "赠予"
CMD_ACCEPT_GIFT = "接收"
CMD_REJECT_GIFT = "拒绝"
CMD_SEARCH_ITEM = "搜索物品"
CMD_RETRIEVE_ALL = "取出所有"
CMD_CREATE_SECT = "创建宗门"
CMD_JOIN_SECT = "加入宗门"
CMD_LEAVE_SECT = "退出宗门"
CMD_MY_SECT = "我的宗门"
CMD_SECT_LIST = "宗门列表"
CMD_SECT_DONATE = "宗门捐献"
CMD_SECT_KICK = "踢出成员"
CMD_SECT_TRANSFER = "宗主传位"
CMD_SECT_TASK = "宗门任务"
CMD_FINISH_SECT_TASK = "完成宗门任务"
CMD_SECT_POSITION = "职位变更"
CMD_RANK_LEVEL = "境界排行"
CMD_RANK_POWER = "战力排行"
CMD_RANK_WEALTH = "灵石排行"
CMD_RANK_SECT = "宗门排行"
CMD_RANK_DEPOSIT = "存款排行"
CMD_RANK_CONTRIBUTION = "贡献排行"
CMD_DUEL = "决斗"
CMD_SPAR = "切磋"
CMD_RIFT_LIST = "秘境列表"
CMD_RIFT_EXPLORE = "探索秘境"
CMD_RIFT_COMPLETE = "完成秘境探索"
CMD_RIFT_EXIT = "退出秘境"
CMD_ADVENTURE_START = "开始历练"
CMD_ADVENTURE_COMPLETE = "完成历练"
CMD_ADVENTURE_STATUS = "历练状态"
CMD_ADVENTURE_INFO = "历练信息"
CMD_ALCHEMY_RECIPES = "丹药配方"
CMD_ALCHEMY_CRAFT = "炼制丹药"
CMD_IMPART_INFO = "传承信息"
CMD_CHANGE_NICKNAME = "改道号"
CMD_BANK_INFO = "银行"
CMD_BANK_DEPOSIT = "存灵石"
CMD_BANK_WITHDRAW = "取灵石"
CMD_BANK_INTEREST = "领取利息"
CMD_BANK_LOAN = "贷款"
CMD_BANK_REPAY = "还款"
CMD_BANK_TRANSACTIONS = "银行流水"
CMD_BANK_BREAKTHROUGH_LOAN = "突破贷款"
CMD_BOUNTY_LIST = "悬赏令"
CMD_BOUNTY_ACCEPT = "接取悬赏"
CMD_BOUNTY_STATUS = "悬赏状态"
CMD_BOUNTY_COMPLETE = "完成悬赏"
CMD_BOUNTY_ABANDON = "放弃悬赏"
CMD_IMPART_CHALLENGE = "传承挑战"
CMD_IMPART_RANKING = "传承排行"
CMD_BLESSED_LAND_INFO = "我的洞天"
CMD_BLESSED_LAND_BUY = "购买洞天"
CMD_BLESSED_LAND_UPGRADE = "升级洞天"
CMD_BLESSED_LAND_COLLECT = "洞天收取"
CMD_BLESSED_LAND_ADVANCE = "进阶洞天"
CMD_SPIRIT_FARM_INFO = "我的灵田"
CMD_SPIRIT_FARM_CREATE = "开垦灵田"
CMD_SPIRIT_FARM_PLANT = "种植"
CMD_SPIRIT_FARM_HARVEST = "收获"
CMD_SPIRIT_FARM_UPGRADE = "升级灵田"
CMD_SEED_SHOP = "种子商店"
CMD_BUY_SEED = "买种子"
CMD_DUAL_CULT_REQUEST = "双修"
CMD_DUAL_CULT_ACCEPT = "接受双修"
CMD_DUAL_CULT_REJECT = "拒绝双修"
CMD_SPIRIT_EYE_INFO = "灵眼信息"
CMD_SPIRIT_EYE_CLAIM = "抢占灵眼"
CMD_SPIRIT_EYE_COLLECT = "灵眼收取"
CMD_SPIRIT_EYE_RELEASE = "释放灵眼"
CMD_REBIRTH = "弃道重修"


class XiuXianPlugin(Star):
    """修仙插件 - 文字修仙游戏"""

    def __init__(self, context: Context, config: PluginConfig):
        super().__init__(context)
        self.config = config
        _current_dir = Path(__file__).parent
        self.config_manager = ConfigManager(_current_dir)

        files_config = self.config.get("FILES", {})
        db_filename = files_config.get("DATABASE_FILE", "")
        if not db_filename:
            plugin_data_path = Path(StarTools.get_data_dir("elainabot_xiuxian"))
            plugin_data_path.mkdir(parents=True, exist_ok=True)
            # 未配置时向后兼容：优先沿用旧默认库名（数据目录/插件目录/cwd 任一存在即视为老库），否则用 schema 默认
            if any((d / "xiuxian_data_v2.db").exists() for d in (plugin_data_path, _current_dir, Path("."))):
                db_filename = "xiuxian_data_v2.db"
            else:
                db_filename = "xiuxian_data_lite.db"
        plugin_data_path = StarTools.get_data_dir("elainabot_xiuxian")
        plugin_data_path.mkdir(parents=True, exist_ok=True)

        # 项目改名迁移：若历史旧目录有数据而新目录为空，自动整体迁移（按时间从新到旧尝试）
        try:
            import shutil as _shutil
            for old_name in ("elainabot_xiuxian", "astrbot_plugin_monixiuxian2"):
                old_data_path = plugin_data_path.parent / old_name
                if old_data_path.exists() and not any(plugin_data_path.iterdir()):
                    _shutil.copytree(old_data_path, plugin_data_path, dirs_exist_ok=True)
                    logger.info(f"【修仙插件】已将旧数据目录 {old_name} 迁移至 {plugin_data_path.name}")
                    break
        except Exception as e:
            logger.warning(f"【修仙插件】旧数据目录迁移检查失败（不影响新库使用）: {e}")

        db_path = plugin_data_path / db_filename
        self.db = DataBase(str(db_path))

        # ===== 基础管理器与处理器 =====
        self.misc_handler = MiscHandler(self.db)
        self.player_handler = PlayerHandler(self.db, self.config, self.config_manager)
        self.equipment_handler = EquipmentHandler(self.db, self.config_manager)
        self.breakthrough_handler = BreakthroughHandler(self.db, self.config_manager, self.config)
        self.pill_handler = PillHandler(self.db, self.config_manager, self.config)
        self.shop_handler = ShopHandler(self.db, self.config, self.config_manager)
        self.storage_ring_handler = StorageRingHandler(self.db, self.config_manager)

        # v3.53.0 丹药图鉴：服用自动收录，档位奖励查看即领
        from .managers.pill_codex_manager import PillCodexManager
        self.pill_codex_mgr = PillCodexManager(self.db, self.config, self.config_manager)
        self.pill_handler.pill_manager.codex_mgr = self.pill_codex_mgr

        from .core import StorageRingManager
        self.storage_ring_mgr = StorageRingManager(self.db, self.config_manager)

        self.combat_mgr = CombatManager()
        self.sect_mgr = SectManager(self.db, self.config_manager)
        self.rift_mgr = RiftManager(self.db, self.config_manager, self.storage_ring_mgr)
        self.rank_mgr = RankingManager(self.db, self.combat_mgr, self.config_manager)
        self.adventure_mgr = AdventureManager(self.db, self.storage_ring_mgr)
        self.alchemy_mgr = AlchemyManager(self.db, self.config_manager, self.storage_ring_mgr,
                                          config=self.config)
        self.impart_mgr = ImpartManager(self.db)

        # ===== 功能处理器 =====
        self.sect_handlers = SectHandlers(self.db, self.sect_mgr, self.config_manager)
        self.combat_handlers = CombatHandlers(self.db, self.combat_mgr, self.config_manager, config=self.config)
        # v3.55.0 心魔挑战：PVE 影子对决
        from .managers.xinmo_manager import XinmoManager
        self.xinmo_mgr = XinmoManager(self.db)
        self.combat_handlers.xinmo_mgr = self.xinmo_mgr
        self.ranking_handlers = RankingHandlers(self.db, self.rank_mgr)
        self.rift_handlers = RiftHandlers(self.db, self.rift_mgr)
        self.adventure_handlers = AdventureHandlers(self.db, self.adventure_mgr)
        self.alchemy_handlers = AlchemyHandlers(self.db, self.alchemy_mgr)
        self.impart_handlers = ImpartHandlers(self.db, self.impart_mgr)
        self.nickname_handler = NicknameHandler(self.db)

        self.bank_mgr = BankManager(self.db, self.config)
        self.bounty_mgr = BountyManager(self.db, self.storage_ring_mgr,
                                        config_manager=self.config_manager)
        self.bank_handlers = BankHandlers(self.db, self.bank_mgr)
        self.bounty_handlers = BountyHandlers(self.db, self.bounty_mgr)

        self.impart_pk_mgr = ImpartPkManager(self.db, self.combat_mgr)
        self.impart_pk_handlers = ImpartPkHandlers(self.db, self.impart_pk_mgr)

        self.blessed_land_mgr = BlessedLandManager(self.db)
        self.blessed_land_handlers = BlessedLandHandlers(self.db, self.blessed_land_mgr)
        self.spirit_farm_mgr = SpiritFarmManager(self.db, self.storage_ring_mgr,
                                                 config=self.config, config_manager=self.config_manager)
        self.spirit_farm_handlers = SpiritFarmHandlers(self.db, self.spirit_farm_mgr)
        self.dual_cult_mgr = DualCultivationManager(self.db)
        self.dual_cult_handlers = DualCultivationHandlers(self.db, self.dual_cult_mgr)
        self.spirit_eye_mgr = SpiritEyeManager(self.db)
        self.spirit_eye_handlers = SpiritEyeHandlers(self.db, self.spirit_eye_mgr)

        # v6.1 系统
        self.robbery_mgr = RobberyManager(self.db, self.storage_ring_mgr)
        self.robbery_handlers = RobberyHandlers(self.db, self.robbery_mgr)
        self.daily_task_mgr = DailyTaskManager(self.db)
        self.daily_task_handlers = DailyTaskHandlers(self.db, self.daily_task_mgr, self.storage_ring_mgr)
        self.world_boss_mgr = WorldBossManager(self.db, self.config_manager, self.storage_ring_mgr,
                                               config=self.config)
        # v7.4：把插件配置注入 CombatManager（PVP 回合数上限等）
        try:
            CombatManager.set_config(self.config)
        except Exception:
            pass
        self.world_boss_handlers = WorldBossHandlers(self.db, self.world_boss_mgr)
        self.reinc_mgr = ReincarnationManager(self.db, self.config_manager, self.storage_ring_mgr)
        self.reinc_handlers = ReincarnationHandlers(self.db, self.reinc_mgr)
        self.tutorial_mgr = TutorialManager(self.db)

        # v6.2 & v6.3
        self.gamble_mgr = GambleManager(self.db, self.config_manager, self.storage_ring_mgr)
        self.gamble_handlers = GambleHandlers(self.db, self.gamble_mgr)
        self.forge_mgr = ForgeManager(self.db, self.config_manager, self.storage_ring_mgr)
        self.forge_handlers = ForgeHandlers(self.db, self.forge_mgr)

        # v6.4 天魔入侵
        self.demon_mgr = DemonInvasionManager(self.db)
        self.demon_handlers = DemonInvasionHandlers(self.db, self.demon_mgr, self.storage_ring_mgr)
        self.demon_handlers.context = self.context

        # v6.5 灵兽系统
        self.pet_mgr = PetManager(self.db, self.storage_ring_mgr, config=self.config)
        self.pet_handlers = PetHandlers(self.db, self.pet_mgr)

        # v3.26.0 镇妖塔 & 功德善堂
        from .managers.tower_manager import TowerManager
        from .managers.merit_manager import MeritManager
        self.tower_mgr = TowerManager(self.db, self.config_manager, self.storage_ring_mgr, self.config)
        self.merit_mgr = MeritManager(self.db, self.storage_ring_mgr)

        # v3.27.0 除妖
        from .managers.hunt_manager import HuntManager
        self.hunt_mgr = HuntManager(self.db, self.config_manager, self.storage_ring_mgr, self.config)

        # v3.28.0 顿悟与道心
        from .managers.enlighten_manager import EnlightenManager
        self.enlighten_mgr = EnlightenManager(self.db)
        self.player_handler.enlighten_mgr = self.enlighten_mgr

        # v3.29.0 云游商人
        from .managers.wander_merchant_manager import WanderMerchantManager
        self.wmerch_mgr = WanderMerchantManager(self.db, self.storage_ring_mgr,
                                               self.pill_handler.pill_manager,
                                               config_manager=self.config_manager)

        # v3.30.0 段位天梯
        from .managers.ladder_manager import LadderManager
        self.ladder_mgr = LadderManager(self.db)
        self.combat_handlers.ladder_mgr = self.ladder_mgr

        # v3.32.0 灵潮事件
        from .managers.spirit_tide_manager import SpiritTideManager
        self.spirit_tide_mgr = SpiritTideManager(self.db)

        # v3.33.0 宗门秘境
        from .managers.sect_raid_manager import SectRaidManager
        self.sect_raid_mgr = SectRaidManager(self.db, self.config_manager, self.storage_ring_mgr)

        # v3.34.0 仙途回忆录
        from .managers.memoir_manager import MemoirManager
        self.memoir_mgr = MemoirManager(self.db)
        self.memoir_mgr.config_manager = self.config_manager

        # v3.35.0 妖兽巢穴入侵
        from .managers.nest_defense_manager import NestDefenseManager
        self.nest_mgr = NestDefenseManager(self.db, self.config_manager, self.storage_ring_mgr)

        # v3.36.0 天道盘
        from .managers.dao_bet_manager import DaoBetManager
        self.dao_bet_mgr = DaoBetManager(self.db)

        # v3.37.0 仙府传功
        from .managers.mentor_manager import MentorManager
        self.mentor_mgr = MentorManager()

        # v3.39.0 丹药合成
        from .managers.pill_synth_manager import PillSynthManager
        self.pill_synth_mgr = PillSynthManager(self.db, self.pill_handler.pill_manager)

        # v3.42.0 灵石红包
        from .managers.redpacket_manager import RedPacketManager
        self.redpacket_mgr = RedPacketManager(self.db, self.config)

        # v3.49.0 修炼周报
        from .managers.weekly_report_manager import WeeklyReportManager
        self.weekly_mgr = WeeklyReportManager(self.db)

        # v3.50.0 天道封号台
        from .managers.title_auction_manager import TitleAuctionManager
        self.title_auction_mgr = TitleAuctionManager(self.db)

        # v3.52.0 灵根品阶
        from .managers.root_grade_manager import RootGradeManager
        self.root_grade_mgr = RootGradeManager(self.db, self.config)

        # v3.51.0 宗门贡献商店
        from .managers.sect_shop_manager import SectShopManager
        self.sect_shop_mgr = SectShopManager(self.db, self.storage_ring_mgr, self.config)

        # v3.45.0 秘境藏宝图
        from .managers.treasure_map_manager import TreasureMapManager
        self.tmap_mgr = TreasureMapManager(self.db, self.storage_ring_mgr, self.config)

        # v6.6 交易坊市
        self.auction_mgr = AuctionManager(self.db, self.storage_ring_mgr, self.config_manager)
        self.auction_handlers = AuctionHandlers(self.db, self.auction_mgr)

        # v6.8 押镖劫道 & 奇遇
        self.escort_mgr = EscortManager(self.db, self.combat_mgr, self.storage_ring_mgr)
        self.encounter_mgr = EncounterManager(self.db, self.storage_ring_mgr)

        # v6.10 生活职业 & 魔潮天灾
        self.life_skill_mgr = LifeSkillManager(self.db, self.storage_ring_mgr)
        self.calamity_mgr = CalamityManager(self.db)

        # v6.16 NPC道侣 & 师徒
        from .managers.social_manager import SocialManager
        self.social_mgr = SocialManager(self.db)
        self.player_handler.social_mgr_ref = self.social_mgr
        self.player_handler.sect_coop_ref = None

        # v6.17 称号系统
        from .managers.title_hooks import TitleHooks
        self.title_hooks = TitleHooks(self.db)
        self.title_mgr = self.title_hooks.title_manager
        self.player_handler.title_hooks = self.title_hooks

        # v6.18 提前退出
        from .managers.exit_manager import ExitManager
        self.exit_mgr = ExitManager(self.db)

        # v6.19 智能下一步提示
        from .managers.next_step import NextStepAdvisor
        self.advisor = NextStepAdvisor(self.db)

        # v6.20 新手七日仙途
        from .managers.first_week import FirstWeekManager
        self.first_week = FirstWeekManager(self.db)
        self.player_handler.first_week_ref = self.first_week

        # v6.20 宗门协作 & 悬赏助力
        from .managers.sect_coop import SectCoopManager, BountyAssist
        self.sect_coop = SectCoopManager(self.db)
        self.bounty_assist = BountyAssist(self.db)
        self.player_handler.sect_coop_ref = self.sect_coop

        # v6.21 装备套装/离线信箱
        from .managers.enhance_systems import EquipSetManager, MailboxManager
        self.equip_sets = EquipSetManager(self.db)
        self.mailbox = MailboxManager(self.db)

        # v3.19.0 十一大新玩法
        from .managers.weather_manager import WeatherManager
        from .managers.collection_manager import CollectionManager
        from .managers.checkin_milestone import CheckinMilestoneManager
        from .managers.season_manager import SeasonManager
        from .managers.tribulation_bet import TribulationBetManager
        from .managers.samsara_manager import SamsaraManager
        from .managers.group_garden_manager import GroupGardenManager
        from .managers.couple_quest_manager import CoupleQuestManager
        from .managers.stronghold_manager import StrongholdManager
        from .managers.rift_enhance import RiftEnhanceManager
        from .managers.player_bounty_manager import PlayerBountyManager
        self.weather_mgr = WeatherManager(self.db)
        # v3.54.0 仙界黄历：每日宜忌全服加成
        from .managers.almanac_manager import AlmanacManager
        self.almanac_mgr = AlmanacManager(self.db)
        self.misc_handler.almanac_ref = self.almanac_mgr
        self.collection_mgr = CollectionManager(self.db, self.title_mgr)
        self.ckms_mgr = CheckinMilestoneManager(self.db)
        self.season_mgr = SeasonManager(self.db)
        self.tribbet_mgr = TribulationBetManager(self.db)
        self.samsara_mgr = SamsaraManager(self.db)
        self.garden_mgr = GroupGardenManager(self.db)
        self.couple_quest_mgr = CoupleQuestManager(self.db)
        self.stronghold_mgr = StrongholdManager(self.db)
        self.rift_enhance_mgr = RiftEnhanceManager(self.db)
        self.pblty_mgr = PlayerBountyManager(self.db)
        # v3.20.0 第二批新玩法
        from .managers.quiz_manager import QuizManager
        from .managers.lucky_wheel_manager import LuckyWheelManager
        from .managers.marriage_manager import MarriageManager
        from .managers.achievement_manager import AchievementManager
        from .managers.pet_battle_manager import PetBattleManager
        from .managers.treasure_hunt_manager import TreasureHuntManager
        self.quiz_mgr = QuizManager(self.db)
        self.wheel_mgr = LuckyWheelManager(self.db)
        self.marriage_mgr = MarriageManager(self.db, self.storage_ring_mgr)
        self.achievement_mgr = AchievementManager(self.db)
        self.petbattle_mgr = PetBattleManager(self.db)
        self.treasure_mgr = TreasureHuntManager(self.db)
        # v3.21.0 第三批新玩法
        from .managers.sect_tech_manager import SectTechManager
        from .managers.tournament_manager import TournamentManager
        from .managers.loot_auction_manager import LootAuctionManager
        self.sect_tech_mgr = SectTechManager(self.db)
        self.tournament_mgr = TournamentManager(self.db)
        self.loot_auction_mgr = LootAuctionManager(self.db)
        # v3.22.0 第四批新玩法
        from .managers.ascension_project_manager import AscensionProjectManager
        self.ascension_mgr = AscensionProjectManager(self.db)
        from .managers.group_chronicle_manager import GroupChronicleManager
        self.chronicle_mgr = GroupChronicleManager(self.db)
        from .managers.title_forge_manager import TitleForgeManager
        from .managers.fortune_stick_manager import FortuneStickManager
        self.title_forge_mgr = TitleForgeManager(self.db, self.title_mgr)
        self.fortune_mgr = FortuneStickManager(self.db)
        # 挂引用给 handler 层（沿用 social_mgr_ref 模式）
        self.player_handler.weather_ref = self.weather_mgr
        self.player_handler.collection_ref = self.collection_mgr
        self.player_handler.ckms_ref = self.ckms_mgr
        self.player_handler.couple_quest_ref = self.couple_quest_mgr
        self.player_handler.samsara_ref = self.samsara_mgr
        self.player_handler.season_ref = self.season_mgr

        # 后台任务句柄
        self.boss_task = None
        self.loan_check_task = None
        self.spirit_eye_task = None
        self.bounty_check_task = None
        self.demon_check_task = None
        self.restock_task = None

        access_control_config = self.config.get("ACCESS_CONTROL", {})
        self.whitelist_groups = [str(g) for g in access_control_config.get("WHITELIST_GROUPS", [])]
        self.boss_admins = [str(a) for a in access_control_config.get("BOSS_ADMINS", [])]

        logger.info(f"【修仙插件】XiuXianPlugin 初始化完成，数据库路径: {db_path}")

    def _check_access(self, event: MessageEvent) -> bool:
        if not self.whitelist_groups: return True
        group_id = event.get_group_id()
        if not group_id: return True
        if str(group_id) in self.whitelist_groups: return True
        return False

    def _check_boss_admin(self, event: MessageEvent) -> bool:
        if not self.boss_admins: return False
        sender_id = str(event.get_sender_id())
        return sender_id in self.boss_admins

    async def _send_access_denied_message(self, event: MessageEvent):
        try:
            await event.send("抱歉，此群聊未在修仙插件的白名单中，无法使用相关功能。")
        except Exception:
            pass

    async def initialize(self):
        await self.db.connect()
        migration_manager = MigrationManager(self.db.conn, self.config_manager)
        await migration_manager.migrate()
        await self.db.ext.ensure_system_config_table()
        # v3.24.0：建表完成后再补性能索引（connect 阶段表尚不存在）
        await self.db.ensure_performance_indexes()

        # 接线图片卡片开关：读取 IMAGE_CARDS 配置并下发给渲染器（此前配置从未被消费）
        try:
            from .utils.image_generator import set_card_flags
            card_cfg = self.config.get("IMAGE_CARDS", {}) or {}
            flags = {"__enabled__": bool(card_cfg.get("ENABLED", True))}
            for key, val in card_cfg.items():
                if key.startswith("CARD_"):
                    flags[key] = bool(val)
            set_card_flags(flags)
        except Exception as e:
            logger.warning(f"【修仙插件】图片卡片开关初始化失败（默认全开）: {e}")

        self.boss_task = asyncio.create_task(self._schedule_boss_spawn())
        self.loan_check_task = asyncio.create_task(self._schedule_loan_check())
        self.spirit_eye_task = asyncio.create_task(self._schedule_spirit_eye_spawn())
        self.bounty_check_task = asyncio.create_task(self._schedule_bounty_check())
        self.demon_check_task = asyncio.create_task(self._schedule_demon_check())
        self.tide_check_task = asyncio.create_task(self._schedule_tide_check())
        # v6.17 商店自动上货
        self.restock_task = asyncio.create_task(self._schedule_restock())
        # v3.32.0 灵潮事件
        self.lichao_task = asyncio.create_task(self._schedule_lichao())

        logger.info("【修仙插件】已加载。")

    async def terminate(self):
        tasks = [t for t in (self.boss_task, self.loan_check_task, self.spirit_eye_task,
                             self.bounty_check_task, self.demon_check_task,
                             getattr(self, "tide_check_task", None), getattr(self, "restock_task", None),
                             getattr(self, "lichao_task", None)) if t]
        for task in tasks:
            task.cancel()
        # 等待后台任务真正退出后再关库，避免任务停在半途事务时连接被关闭导致写入丢失
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await self.db.close()
        logger.info("【修仙插件】已卸载。")

    def _warn_no_whitelist(self, event_name: str):
        """全服事件广播因未配置白名单而被丢弃时提示管理员"""
        if not hasattr(self, "_whitelist_warned"):
            self._whitelist_warned = set()
        if event_name not in self._whitelist_warned:
            self._whitelist_warned.add(event_name)
            logger.warning(f"【修仙插件】{event_name} 广播被跳过：未配置白名单 WHITELIST_GROUPS，全服事件将不会通知任何群聊！")

    async def _title_bump(self, user_id: str, key: str, count: int = 1) -> str:
        """称号计数颁发（玩法处一行调用）"""
        try:
            player = await self.db.get_player_by_id(user_id)
            if not player:
                return ""
            return await self.title_hooks.bump(player, key, count)
        except Exception:
            return ""

    async def _extract_at_target(self, event, arg: str = "") -> str:
        """统一的目标解析：框架 mentions（@某人） > 道号 > CQ码/纯数字ID。

        修复：ElainaBot 里被 @ 用户来自 event.mentions（dict 列表，id 是 openid，
        **不是纯数字**），旧实现靠 At 组件 + isdigit 判定，导致「决斗 @某人」永远识别不到。
        现在直接按框架结构解析，并且允许用道号指定目标（/决斗 李逍遥）。
        """
        target_id = await resolve_target_id(self.db, event, arg)
        if target_id:
            return target_id
        # 兜底：CQ 码文本（部分适配器会把 @ 转成 [CQ:at,qq=xxx] 塞进正文）
        if arg:
            try:
                sender_id = str(event.get_sender_id())
            except Exception:
                sender_id = ""
            cq = re.search(r'\[CQ:at,qq=([^\]]+)\]', arg)
            if cq and cq.group(1) != sender_id:
                return cq.group(1)
        return ""

    def _safe_int(self, val: str, default: int = 0, lo: int = None, hi: int = None) -> int:
        """安全整数解析（支持全角数字，范围钳制）"""
        try:
            v = int(str(val).strip().translate(str.maketrans("０１２３４５６７８９", "0123456789")) or default)
        except (ValueError, TypeError):
            return default
        if lo is not None and v < lo:
            return lo
        if hi is not None and v > hi:
            return hi
        return v



    async def _schedule_boss_spawn(self):
        """世界Boss调度。

        v6.19：每周随机 3 次 + 15 分钟预告。
        v7.4：默认改为**常驻模式**（`WORLD_BOSS_CONFIG.PERMANENT=true`）——
              没有存活 Boss 就立刻刷一只，击杀后立即补刷，无次数上限；
              原"每周 3 次"计划仅在关掉开关时保留。
        """
        while True:
            try:
                await self.db.ensure_connection()
                await asyncio.sleep(60)
                now = int(time.time())

                # 清理过期未击杀的旧世界Boss
                async with self.db.conn.execute(
                    "SELECT boss_id FROM world_boss WHERE status=1 AND expire_time < ?", (now,)
                ) as cur:
                    if await cur.fetchone():
                        await self.db.conn.execute(
                            "UPDATE world_boss SET status=3 WHERE status=1 AND expire_time < ?", (now,))
                        await self.db.conn.commit()
                        logger.info("【修仙插件】清理了超时未击杀的世界Boss")

                # 历史行裁剪：只留最近 50 条（常驻模式刷新频繁，防表膨胀）
                try:
                    await self.db.conn.execute(
                        "DELETE FROM world_boss WHERE boss_id NOT IN "
                        "(SELECT boss_id FROM world_boss ORDER BY boss_id DESC LIMIT 50)")
                    await self.db.conn.commit()
                except Exception:
                    pass

                # 已有存活 Boss 则不调度
                async with self.db.conn.execute("SELECT boss_id FROM world_boss WHERE status=1") as cur:
                    if await cur.fetchone():
                        continue

                # ===== v7.4 常驻模式：没有存活 Boss 就直接刷（击杀即刷的兜底）=====
                if getattr(self.world_boss_mgr, "permanent", False):
                    success, msg = await self.world_boss_mgr.spawn_boss()
                    if success:
                        logger.info("【修仙插件】世界Boss常驻刷新")
                        await self._broadcast_world_boss_spawn(msg)
                    continue

                # 本周调度计划
                plan_str = await self.db.ext.get_system_config("boss_week_plan")
                week_key = time.strftime("%G-W%V")
                plan = None
                if plan_str:
                    try:
                        plan_data = json.loads(plan_str)
                        if plan_data.get("week") == week_key:
                            plan = plan_data
                    except Exception:
                        plan = None
                if not plan:
                    days = random.sample(range(7), 3)
                    events = []
                    for d in days:
                        base = time.strptime(week_key + "-1", "%G-W%V-%u")
                        base_ts = int(time.mktime((base.tm_year, base.tm_mon, base.tm_mday, 0, 0, 0, 0, 0, -1)))
                        base_ts += d * 86400
                        spawn_at = base_ts + random.randint(10, 22) * 3600 + random.choice([0, 1800])
                        events.append(spawn_at)
                    events = sorted(e for e in events if e > now)
                    plan = {"week": week_key, "events": events}
                    await self.db.ext.set_system_config("boss_week_plan", json.dumps(plan))
                    logger.info(f"【修仙插件】本周世界Boss计划：{len(events)} 场")

                if plan["events"]:
                    next_at = plan["events"][0]
                    announced_key = f"boss_preannounced_{next_at}"
                    announced = await self.db.ext.get_system_config(announced_key)
                    if not announced and 0 < next_at - now <= 900:
                        pre_msg = await self.world_boss_mgr.preannounce()
                        await self.db.ext.set_system_config(announced_key, "1")
                        await self._broadcast_world_boss_spawn(pre_msg)
                        logger.info("【修仙插件】世界Boss 15 分钟预告已广播")
                        continue

                    if now >= next_at:
                        plan["events"].pop(0)
                        await self.db.ext.set_system_config("boss_week_plan", json.dumps(plan))
                        success, msg = await self.world_boss_mgr.spawn_boss()
                        if success:
                            logger.info("【修仙插件】世界Boss已降临")
                            await self._broadcast_world_boss_spawn(msg)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Boss生成任务异常: {e}")
                await asyncio.sleep(120)

    async def _schedule_loan_check(self):
        retry_count = 0
        max_retry_delay = 3600
        while True:
            try:
                await self.db.ensure_connection()
                await asyncio.sleep(3600)
                processed = await self.bank_mgr.check_and_process_overdue_loans()
                if processed:
                    logger.info(f"【修仙插件】处理了 {len(processed)} 笔逾期贷款")
                    for loan_info in processed:
                        if loan_info.get("death"):
                            await self._broadcast_loan_death(loan_info)
                retry_count = 0
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"贷款检查任务异常: {e}")
                retry_count += 1
                delay = min(60 * (2 ** retry_count), max_retry_delay)
                await asyncio.sleep(delay)

    async def _schedule_demon_check(self):
        """定时检查天魔入侵是否超时并自动结算"""
        while True:
            try:
                await self.db.ensure_connection()
                await asyncio.sleep(300)
                is_active = await self.db.ext.get_system_config("demon_invasion_active")
                if is_active == "1":
                    end_time_str = await self.db.ext.get_system_config("demon_invasion_end_time")
                    if end_time_str and end_time_str.isdigit() and int(time.time()) > int(end_time_str):
                        success, msg = await self.demon_mgr.end_invasion()
                        if success:
                            logger.info(f"【修仙插件】天魔入侵超时自动结算：{msg}")
                            await self._broadcast_world_boss_spawn(msg)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"天魔入侵检查任务异常: {e}")
                await asyncio.sleep(60)

    async def _schedule_spirit_eye_spawn(self):
        retry_count = 0
        max_retry_delay = 3600
        while True:
            try:
                await self.db.ensure_connection()
                spawn_interval = 7200
                next_spawn_str = await self.db.ext.get_system_config("spirit_eye_next_spawn_time")
                current_time = int(time.time())
                if next_spawn_str:
                    next_spawn_time = int(next_spawn_str)
                    remaining = next_spawn_time - current_time
                    if remaining > 0:
                        await asyncio.sleep(remaining)
                else:
                    next_spawn_time = current_time + spawn_interval
                    await self.db.ext.set_system_config("spirit_eye_next_spawn_time", str(next_spawn_time))
                    await asyncio.sleep(spawn_interval)
                success, msg = await self.spirit_eye_mgr.spawn_spirit_eye()
                if success:
                    logger.info(f"【修仙插件】{msg}")
                    await self._broadcast_spirit_eye_spawn(msg)
                next_spawn_time = int(time.time()) + spawn_interval
                await self.db.ext.set_system_config("spirit_eye_next_spawn_time", str(next_spawn_time))
                retry_count = 0
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"灵眼生成任务异常: {e}")
                retry_count += 1
                delay = min(60 * (2 ** retry_count), max_retry_delay)
                await asyncio.sleep(delay)

    async def _schedule_bounty_check(self):
        while True:
            try:
                await self.db.ensure_connection()
                await asyncio.sleep(1800)
                expired = await self.bounty_mgr.check_and_expire_bounties()
                if expired > 0:
                    logger.info(f"【修仙插件】处理了 {expired} 个过期悬赏任务")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"悬赏检查任务异常: {e}")
                await asyncio.sleep(60)

    async def _schedule_tide_check(self):
        """定时检查魔潮：到期结算 + 周六/月初自动开启 + 月度称号"""
        while True:
            try:
                await self.db.ensure_connection()
                await asyncio.sleep(300)
                settled, msg = await self.calamity_mgr.auto_check()
                if settled and msg:
                    logger.info(f"【修仙插件】魔潮事件：{msg.splitlines()[0]}")
                    await self._broadcast_world_boss_spawn(msg)

                # v3.19.0 新玩法定时钩子：天骄榜赛季结算 / 灵脉周结 / 每日天象首播
                try:
                    season_summary = await self.season_mgr.ensure_season()
                    if season_summary:
                        await self._broadcast_world_boss_spawn(season_summary)
                except Exception as e:
                    logger.warning(f"天骄榜赛季检查异常: {e}")
                try:
                    stronghold_summary = await self.stronghold_mgr.weekly_settle()
                    if stronghold_summary:
                        await self._broadcast_world_boss_spawn(stronghold_summary)
                except Exception as e:
                    logger.warning(f"灵脉周结异常: {e}")
                try:
                    weather_data = await self.weather_mgr.ensure_today()
                    today = time.strftime("%Y%m%d")
                    bc_key = f"weather_bc_{today}"
                    if weather_data.get("date") == today and not await self.db.ext.get_system_config(bc_key):
                        await self.db.ext.set_system_config(bc_key, "1")
                        text = await self.weather_mgr.get_weather_text()
                        if text:
                            await self._broadcast_world_boss_spawn(text)
                except Exception as e:
                    logger.warning(f"每日天象播报异常: {e}")
                # v3.54.0 仙界黄历每日播报（日键一次性）
                try:
                    alm_text = await self.almanac_mgr.ensure_daily_broadcast()
                    if alm_text:
                        await self._broadcast_world_boss_spawn(alm_text)
                except Exception as e:
                    logger.warning(f"每日黄历播报异常: {e}")
                # v3.20.0 天材地宝定时刷新（30% 概率，刷新即全服广播）
                try:
                    spawned, treasure_text = await self.treasure_mgr.try_spawn()
                    if spawned and treasure_text:
                        await self._broadcast_world_boss_spawn(treasure_text)
                except Exception as e:
                    logger.warning(f"天材地宝刷新异常: {e}")
                # v3.21.0 斗法台周五自动开赛 + 拍卖行到期落槌
                try:
                    tnm_text = await self.tournament_mgr.run()
                    if tnm_text:
                        await self._broadcast_world_boss_spawn(tnm_text)
                except Exception as e:
                    logger.warning(f"斗法台开赛异常: {e}")
                try:
                    auction_text = await self.loot_auction_mgr.settle()
                    if auction_text:
                        await self._broadcast_world_boss_spawn(auction_text)
                except Exception as e:
                    logger.warning(f"拍卖行落槌异常: {e}")
                # v3.23.0 渡劫观礼密封开奖 + 日键清理
                try:
                    tribbet_text = await self.tribbet_mgr.tick()
                    if tribbet_text:
                        await self._broadcast_world_boss_spawn(tribbet_text)
                except Exception as e:
                    logger.warning(f"观礼开奖异常: {e}")
                try:
                    purge_key = f"purge_done_{time.strftime('%Y%m%d')}"
                    if time.strftime("%H%M") >= "0400" and not await self.db.ext.get_system_config(purge_key):
                        n = await self.db.ext.purge_dated_config_keys(8)
                        await self.db.ext.set_system_config(purge_key, "1")
                        if n:
                            logger.info(f"【修仙插件】清理过期日键 {n} 条")
                except Exception as e:
                    logger.warning(f"日键清理异常: {e}")
                # v3.22.0 修仙群史：每日首次循环广播昨日大事记
                try:
                    if await self.chronicle_mgr.mark_broadcast():
                        chronicle_text = await self.chronicle_mgr.build_daily()
                        if chronicle_text:
                            await self._broadcast_world_boss_spawn(chronicle_text)
                except Exception as e:
                    logger.warning(f"修仙群史播报异常: {e}")

                # v6.21 月度称号：每月1日自动颁发全服之最
                try:
                    month_key = time.strftime("%Y%m")
                    month_cfg_key = f"month_title_{month_key}"
                    done = await self.db.ext.get_system_config(month_cfg_key)
                    if not done and time.localtime().tm_mday == 1:
                        players = await self.db.get_all_players()
                        if players:
                            from .managers.title_manager import TitleManager
                            tm = TitleManager(self.db)
                            top_exp = max(players, key=lambda p: p.experience)
                            top_karma = max(players, key=lambda p: (p.karma or 0))
                            granted_any = False
                            for p, title in ((top_exp, "月度人杰"), (top_karma, "月度大善")):
                                ok, _ = tm.grant(p, title)
                                if ok:
                                    # grant 只改内存对象，必须落库，否则称号随临时对象一起丢失
                                    await self.db.update_player_fields(p.user_id, permanent_bonus=p.permanent_bonus)
                                    granted_any = True
                            if granted_any:
                                broadcast = (
                                    f"🏆【月度盛典】新的一月，天道册封上月之最：\n"
                                    f"  · 修为至尊：【{top_exp.user_name or '无名道友'}】\n"
                                    f"  · 第一大善：【{top_karma.user_name or '无名道友'}】\n"
                                    f"获得月度限定称号，全服敬仰！"
                                )
                                await self._broadcast_world_boss_spawn(broadcast)
                            # 颁发成功后才写当月标记，失败时下轮可重试
                            await self.db.ext.set_system_config(month_cfg_key, "1")
                except Exception as e:
                    logger.error(f"月度称号颁发异常: {e}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"魔潮检查任务异常: {e}")
                await asyncio.sleep(60)

    async def _schedule_restock(self):
        """v6.18 商店自动上货：每 10 分钟检查三阁"""
        while True:
            try:
                await self.db.ensure_connection()
                await asyncio.sleep(600)
                n, detail = await self.shop_handler.auto_restock()
                if n:
                    logger.info(f"【修仙插件】自动上货完成（{n} 阁）：{detail}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"自动上货任务异常: {e}")
                await asyncio.sleep(120)

    async def _schedule_lichao(self):
        """v3.32.0 灵潮事件：每 5 分钟判定一次，开启则全服播报"""
        while True:
            try:
                await self.db.ensure_connection()
                await asyncio.sleep(300)
                msg = await self.spirit_tide_mgr.maybe_start()
                if msg:
                    await self._broadcast_world_boss_spawn(msg)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"灵潮任务异常: {e}")
                await asyncio.sleep(120)

    async def _broadcast_world_boss_spawn(self, msg: str):
        """广播全服事件"""
        from .compat.api.event import MessageChain
        if not self.whitelist_groups:
            self._warn_no_whitelist("世界Boss/魔潮")
            return
        message_chain = MessageChain().message(msg)
        try:
            platforms = self.context.platform_manager.get_insts()
            for platform in platforms:
                platform_name = platform.meta().name if hasattr(platform, 'meta') and callable(platform.meta) else "unknown"
                for group_id in self.whitelist_groups:
                    umo = f"{platform_name}:GroupMessage:{group_id}"
                    try:
                        await self.context.send_message(umo, message_chain)
                    except Exception as e:
                        logger.warning(f"【修仙插件】广播失败 (群{group_id}): {e}")
        except Exception as e:
            logger.error(f"【修仙插件】广播异常: {e}")

    async def _broadcast_loan_death(self, loan_info: dict):
        from .compat.api.event import MessageChain
        if not self.whitelist_groups:
            self._warn_no_whitelist("贷款追杀")
            return
        player_name = loan_info.get("player_name", "某修士")
        principal = loan_info.get("principal", 0)
        broadcast_msg = (
            f"💀 银行追杀公告 💀\n"
            f"━━━━━━━━━━━━━━━\n"
            f"修士【{player_name}】因贷款逾期未还\n"
            f"欠款：{principal:,} 灵石\n"
            f"已被灵石银行追杀致死！\n"
            f"━━━━━━━━━━━━━━━\n"
            f"⚠️ 借贷有风险，还款需及时！"
        )
        message_chain = MessageChain().message(broadcast_msg)
        try:
            platforms = self.context.platform_manager.get_insts()
            for platform in platforms:
                platform_name = platform.meta().name if hasattr(platform, 'meta') and callable(platform.meta) else "unknown"
                for group_id in self.whitelist_groups:
                    umo = f"{platform_name}:GroupMessage:{group_id}"
                    try:
                        await self.context.send_message(umo, message_chain)
                    except Exception as e:
                        logger.warning(f"【修仙插件】贷款追杀广播失败 (群{group_id}): {e}")
        except Exception as e:
            logger.error(f"【修仙插件】贷款追杀广播异常: {e}")

    async def _broadcast_spirit_eye_spawn(self, msg: str):
        from .compat.api.event import MessageChain
        if not self.whitelist_groups:
            self._warn_no_whitelist("灵眼降临")
            return
        broadcast_msg = f"👁️ {msg}\n💡 使用 /灵眼信息 查看详情"
        message_chain = MessageChain().message(broadcast_msg)
        try:
            platforms = self.context.platform_manager.get_insts()
            for platform in platforms:
                platform_name = platform.meta().name if hasattr(platform, 'meta') and callable(platform.meta) else "unknown"
                for group_id in self.whitelist_groups:
                    umo = f"{platform_name}:GroupMessage:{group_id}"
                    try:
                        await self.context.send_message(umo, message_chain)
                    except Exception as e:
                        logger.warning(f"【修仙插件】灵眼广播发送失败 (群{group_id}): {e}")
        except Exception as e:
            logger.error(f"【修仙插件】灵眼广播异常: {e}")

    # ================= 指令注册区 =================

    @filter.command(CMD_HELP, "显示帮助信息（可带关键字过滤：/修仙帮助 签到）")
    @require_whitelist
    async def handle_help(self, event: MessageEvent, keyword: str = ""):
        async for r in self.misc_handler.handle_help(event, keyword): yield r

    @filter.command(CMD_START_XIUXIAN, "开始你的修仙之路：/我要修仙 <职业> <道号>")
    @require_whitelist
    async def handle_start_xiuxian(self, event: MessageEvent, args: str = ""):
        async for r in self.player_handler.handle_start_xiuxian(event, args): yield r

    @filter.command(CMD_PLAYER_INFO, "查看你的角色信息")
    @require_whitelist
    async def handle_player_info(self, event: MessageEvent):
        async for r in self.player_handler.handle_player_info(event): yield r

    @filter.command(CMD_REBIRTH, "弃道重修（7天一次）")
    @require_whitelist
    async def handle_rebirth(self, event: MessageEvent, confirm: str = ""):
        async for r in self.player_handler.handle_rebirth(event, confirm): yield r

    @filter.command(CMD_START_CULTIVATION, "开始闭关修炼")
    @require_whitelist
    async def handle_start_cultivation(self, event: MessageEvent):
        async for r in self.player_handler.handle_start_cultivation(event): yield r

    @filter.command(CMD_END_CULTIVATION, "结束闭关修炼")
    @require_whitelist
    async def handle_end_cultivation(self, event: MessageEvent):
        async for r in self.player_handler.handle_end_cultivation(event):
            yield r

    @filter.command(CMD_CHECK_IN, "每日签到领取灵石")
    @require_whitelist
    async def handle_check_in(self, event: MessageEvent):
        async for r in self.player_handler.handle_check_in(event):
            yield r

    @filter.command(CMD_SHOW_EQUIPMENT, "查看已装备的物品")
    @require_whitelist
    async def handle_show_equipment(self, event: MessageEvent):
        async for r in self.equipment_handler.handle_show_equipment(event): yield r

    @filter.command(CMD_EQUIP_ITEM, "装备物品")
    @require_whitelist
    async def handle_equip_item(self, event: MessageEvent, item_name: str = ""):
        async for r in self.equipment_handler.handle_equip_item(event, item_name): yield r

    @filter.command(CMD_UNEQUIP_ITEM, "卸下装备")
    @require_whitelist
    async def handle_unequip_item(self, event: MessageEvent, slot_or_name: str = ""):
        async for r in self.equipment_handler.handle_unequip_item(event, slot_or_name): yield r

    # ===== v3.49.0 修炼周报 =====
    @filter.command("修炼周报", "查看本周修炼数据总览")
    @require_whitelist
    async def handle_weekly_report(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.weekly_mgr.get_report(player))

    @filter.command("突破记录", "查看突破心得录（统计+近期50次）")
    @require_whitelist
    async def handle_breakthrough_log(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.breakthrough_handler.breakthrough_manager.get_breakthrough_stats(player))

    @filter.command(CMD_BREAKTHROUGH_INFO, "查看突破信息")
    @require_whitelist
    async def handle_breakthrough_info(self, event: MessageEvent):
        async for r in self.breakthrough_handler.handle_breakthrough_info(event): yield r

    @filter.command(CMD_BREAKTHROUGH, "尝试突破境界")
    @require_whitelist
    async def handle_breakthrough(self, event: MessageEvent, pill_name: str = ""):
        async for r in self.breakthrough_handler.handle_breakthrough(event, pill_name):
            yield r
        player = await self.db.get_player_by_id(event.get_sender_id())
        if player:
            tutorial_msg = await self.tutorial_mgr.check_and_advance(player, "breakthrough")
            if tutorial_msg:
                yield event.plain_result(tutorial_msg)
            # 称号：境界型 + 师德联动（弟子突破）
            try:
                tmsg = await self.title_hooks.bump_value(player, "breakthrough", player.level_index)
                if tmsg: yield event.plain_result(tmsg)
            except Exception:
                pass
            # 智能下一步提示
            try:
                advise = await self.advisor.advise(player, "breakthrough")
                if advise: yield event.plain_result(advise)
            except Exception:
                pass
            # 七日任务：突破
            try:
                await self.first_week.record_action(player, "breakthrough")
            except Exception:
                pass
            try:
                from .managers.social_manager import SocialManager
                _, mentor_msg = await SocialManager(self.db).on_disciple_breakthrough(player.user_id)
                if mentor_msg: yield event.plain_result(mentor_msg)
            except Exception:
                pass

    @filter.command(CMD_USE_PILL, "服用丹药")
    @require_whitelist
    async def handle_use_pill(self, event: MessageEvent, pill_name: str = ""):
        async for r in self.pill_handler.handle_use_pill(event, pill_name): yield r

    @filter.command(CMD_SHOW_PILLS, "查看丹药背包")
    @require_whitelist
    async def handle_show_pills(self, event: MessageEvent):
        async for r in self.pill_handler.handle_show_pills(event): yield r

    @filter.command(CMD_PILL_INFO, "查看丹药信息")
    @require_whitelist
    async def handle_pill_info(self, event: MessageEvent, pill_name: str = ""):
        async for r in self.pill_handler.handle_pill_info(event, pill_name): yield r

    @filter.command("丹药图鉴", "查看丹药图鉴：服用过的丹药自动收录，按收集比例自动发放灵石修为档位奖励")
    @require_whitelist
    async def handle_pill_codex(self, event: MessageEvent):
        async for r in self.pill_handler.handle_pill_codex(event): yield r

    @filter.command(CMD_PILL_PAVILION, "查看丹阁丹药")
    @require_whitelist
    async def handle_pill_pavilion(self, event: MessageEvent):
        async for r in self.shop_handler.handle_pill_pavilion(event): yield r

    @filter.command(CMD_WEAPON_PAVILION, "查看器阁武器")
    @require_whitelist
    async def handle_weapon_pavilion(self, event: MessageEvent):
        async for r in self.shop_handler.handle_weapon_pavilion(event): yield r

    @filter.command(CMD_TREASURE_PAVILION, "查看百宝阁物品")
    @require_whitelist
    async def handle_treasure_pavilion(self, event: MessageEvent):
        async for r in self.shop_handler.handle_treasure_pavilion(event): yield r

    @filter.command(CMD_ITEM_INFO, "查看物品详细效果")
    @require_whitelist
    async def handle_item_info(self, event: MessageEvent, item_name: str = ""):
        async for r in self.shop_handler.handle_item_info(event, item_name): yield r

    @filter.command(CMD_BUY, "购买物品")
    @require_whitelist
    async def handle_buy(self, event: MessageEvent, item_name: str = ""):
        async for r in self.shop_handler.handle_buy(event, item_name): yield r

    @filter.command("购买物品", "购买物品（无空格连写形式）")
    @require_whitelist
    async def handle_buy_compact(self, event: MessageEvent, item_name: str = ""):
        # 兼容 "购买物品玄铁 5" / "购买物品 玄铁"：剥离"购买物品"前缀后走同一逻辑
        try:
            raw = (event.get_message_str() or "").strip().lstrip('/').lstrip('#').strip()
        except Exception:
            raw = ""
        if raw.startswith("购买物品"):
            raw = raw[len("购买物品"):].strip()
        async for r in self.shop_handler.handle_buy(event, raw): yield r

    @filter.command(CMD_STORAGE_RING, "查看储物戒信息")
    @require_whitelist
    async def handle_storage_ring(self, event: MessageEvent):
        async for r in self.storage_ring_handler.handle_storage_ring(event): yield r

    @filter.command(CMD_RETRIEVE_ITEM, "从储物戒取出物品")
    @require_whitelist
    async def handle_retrieve_item(self, event: MessageEvent, args: str = ""):
        async for r in self.storage_ring_handler.handle_retrieve_item(event, args): yield r

    @filter.command(CMD_UPGRADE_RING, "升级储物戒")
    @require_whitelist
    async def handle_upgrade_ring(self, event: MessageEvent, ring_name: str = ""):
        async for r in self.storage_ring_handler.handle_upgrade_ring(event, ring_name): yield r

    @filter.command(CMD_DISCARD_ITEM, "丢弃储物戒中的物品")
    @require_whitelist
    async def handle_discard_item(self, event: MessageEvent, args: str = ""):
        async for r in self.storage_ring_handler.handle_discard_item(event, args): yield r

    @filter.command(CMD_GIFT_ITEM, "赠予物品给其他玩家")
    @require_whitelist
    async def handle_gift_item(self, event: MessageEvent, args: str = ""):
        async for r in self.storage_ring_handler.handle_gift_item(event, args): yield r

    @filter.command(CMD_ACCEPT_GIFT, "接收赠予的物品")
    @require_whitelist
    async def handle_accept_gift(self, event: MessageEvent):
        async for r in self.storage_ring_handler.handle_accept_gift(event): yield r

    @filter.command(CMD_REJECT_GIFT, "拒绝赠予的物品")
    @require_whitelist
    async def handle_reject_gift(self, event: MessageEvent):
        async for r in self.storage_ring_handler.handle_reject_gift(event): yield r

    @filter.command(CMD_SEARCH_ITEM, "搜索储物戒物品")
    @require_whitelist
    async def handle_search_item(self, event: MessageEvent, keyword: str = ""):
        async for r in self.storage_ring_handler.handle_search_item(event, keyword): yield r

    @filter.command("放入", "把丹药或装备放回储物戒")
    @require_whitelist
    async def handle_put_item(self, event: MessageEvent, args: str = ""):
        async for r in self.storage_ring_handler.handle_put_item(event, args):
            yield r

    @filter.command(CMD_RETRIEVE_ALL, "批量取出物品")
    @require_whitelist
    async def handle_retrieve_all(self, event: MessageEvent, category: str = ""):
        async for r in self.storage_ring_handler.handle_retrieve_all(event, category): yield r

    # ===== 宗门 =====
    @filter.command(CMD_CREATE_SECT, "创建宗门")
    @require_whitelist
    async def handle_create_sect(self, event: MessageEvent, name: str = ""):
        if not name:
            yield event.plain_result(f"请输入宗门名称，例如：/{CMD_CREATE_SECT} 逍遥门")
            return
        async for r in self.sect_handlers.handle_create_sect(event, name): yield r

    @filter.command(CMD_JOIN_SECT, "加入宗门")
    @require_whitelist
    async def handle_join_sect(self, event: MessageEvent, name: str = ""):
        if not name:
            yield event.plain_result(f"请输入要加入的宗门名称，例如：/{CMD_JOIN_SECT} 逍遥门")
            return
        async for r in self.sect_handlers.handle_join_sect(event, name): yield r

    @filter.command(CMD_LEAVE_SECT, "退出当前宗门")
    @require_whitelist
    async def handle_leave_sect(self, event: MessageEvent):
        async for r in self.sect_handlers.handle_leave_sect(event): yield r

    @filter.command(CMD_MY_SECT, "查看我的宗门信息")
    @require_whitelist
    async def handle_my_sect(self, event: MessageEvent):
        async for r in self.sect_handlers.handle_my_sect(event): yield r

    @filter.command(CMD_SECT_TASK, "执行宗门任务")
    @require_whitelist
    async def handle_sect_task(self, event: MessageEvent):
        async for r in self.sect_handlers.handle_sect_task(event): yield r

    @filter.command(CMD_FINISH_SECT_TASK, "完成宗门任务")
    @require_whitelist
    async def handle_finish_sect_task(self, event: MessageEvent):
        async for r in self.sect_handlers.handle_finish_sect_task(event): yield r

    @filter.command(CMD_SECT_LIST, "查看宗门列表")
    @require_whitelist
    async def handle_sect_list(self, event: MessageEvent):
        async for r in self._collect_card(event, self.sect_handlers.handle_sect_list(event),
                                          "sect", "🏯 宗门列表", "仙盟林立 · 强者为尊"):
            yield r

    @filter.command(CMD_SECT_DONATE, "宗门捐献")
    @require_whitelist
    async def handle_sect_donate(self, event: MessageEvent, amount: str = "0"):
        try: amount_int = int(amount)
        except ValueError:
            yield event.plain_result("请输入正确的数字！")
            return
        if amount_int <= 0:
             yield event.plain_result(f"请输入捐献数量，例如：/{CMD_SECT_DONATE} 1000")
             return
        async for r in self.sect_handlers.handle_donate(event, amount_int): yield r

    @filter.command(CMD_SECT_KICK, "踢出宗门成员")
    @require_whitelist
    async def handle_sect_kick(self, event: MessageEvent, target: str = ""):
        async for r in self.sect_handlers.handle_kick_member(event, target): yield r

    @filter.command(CMD_SECT_TRANSFER, "宗主传位")
    @require_whitelist
    async def handle_sect_transfer(self, event: MessageEvent, target: str = ""):
        async for r in self.sect_handlers.handle_transfer(event, target): yield r

    @filter.command(CMD_SECT_POSITION, "变更成员职位")
    @require_whitelist
    async def handle_sect_position(self, event: MessageEvent, target: str = "", position: str = "-1"):
        try: pos_int = int(position)
        except ValueError:
            yield event.plain_result("职位必须是数字！")
            return
        if pos_int < 0:
            yield event.plain_result(f"请输入目标和职位ID(0-4)，例如：/{CMD_SECT_POSITION} @某人 1")
            return
        async for r in self.sect_handlers.handle_position_change(event, target, pos_int): yield r

    # ===== 排行榜（v3.25.0 全部升级仙侠卡片）=====
    @filter.command(CMD_RANK_LEVEL, "境界排行")
    @require_whitelist
    async def handle_rank_level(self, event: MessageEvent):
        async for r in self._collect_card(event, self.ranking_handlers.handle_rank_level(event),
                                          "rank", "🏔️ 境界排行", "修行界风云榜"):
            yield r

    @filter.command(CMD_RANK_POWER, "战力排行")
    @require_whitelist
    async def handle_rank_power(self, event: MessageEvent):
        async for r in self._collect_card(event, self.ranking_handlers.handle_rank_power(event),
                                          "rank", "⚔️ 战力排行", "修行界风云榜"):
            yield r

    @filter.command(CMD_RANK_WEALTH, "财富排行")
    @require_whitelist
    async def handle_rank_wealth(self, event: MessageEvent):
        async for r in self._collect_card(event, self.ranking_handlers.handle_rank_wealth(event),
                                          "rank", "💰 灵石排行", "修行界风云榜"):
            yield r

    @filter.command(CMD_RANK_SECT, "宗门排行")
    @require_whitelist
    async def handle_rank_sect(self, event: MessageEvent):
        async for r in self._collect_card(event, self.ranking_handlers.handle_rank_sect(event),
                                          "rank", "🏯 宗门排行", "修行界风云榜"):
            yield r

    @filter.command(CMD_RANK_DEPOSIT, "存款排行")
    @require_whitelist
    async def handle_rank_deposit(self, event: MessageEvent):
        async for r in self._collect_card(event, self.ranking_handlers.handle_rank_deposit(event),
                                          "rank", "🏦 存款排行", "修行界风云榜"):
            yield r

    @filter.command(CMD_RANK_CONTRIBUTION, "贡献排行")
    @require_whitelist
    async def handle_rank_contribution(self, event: MessageEvent):
        async for r in self._collect_card(event, self.ranking_handlers.handle_rank_sect_contribution(event),
                                          "rank", "✨ 贡献排行", "修行界风云榜"):
            yield r

    # ===== 战斗 =====
    @filter.command(CMD_DUEL, "决斗")
    @require_whitelist
    async def handle_duel(self, event: MessageEvent, target: str = ""):
        user_id = event.get_sender_id()
        async for r in self.combat_handlers.handle_duel(event, target):
            yield r
        # 只有获胜才计入 win_pvp 任务进度（结果按 user_id 隔离，取后即清）
        last_result = self.combat_handlers.last_duel_result.pop(user_id, None)
        if last_result and last_result.get("winner") == user_id:
            await self.db.ext.add_task_progress(user_id, "win_pvp", 1)

    @filter.command(CMD_SPAR, "切磋")
    @require_whitelist
    async def handle_spar(self, event: MessageEvent, target: str = ""):
        user_id = event.get_sender_id()
        async for r in self.combat_handlers.handle_spar(event, target):
            yield r
        # 真正开打（非冷却被拒）才计入 spar 任务进度
        if self.combat_handlers.last_spar_fought.pop(user_id, False):
            await self.db.ext.add_task_progress(user_id, "spar", 1)
            await self._title_bump(user_id, "spar_count")
        # 悬赏联动（spar/pvp tag）
            player = await self.db.get_player_by_id(user_id)
            if player:
                await self.bounty_mgr.add_bounty_progress(player, "spar", 1)
                await self.bounty_mgr.add_bounty_progress(player, "pvp", 1)

    # ===== 秘境 =====
    @filter.command(CMD_RIFT_LIST, "秘境列表")
    @require_whitelist
    async def handle_rift_list(self, event: MessageEvent):
        async for r in self._collect_card(event, self.rift_handlers.handle_rift_list(event),
                                          "rift", "🌀 秘境列表", "天开异境 · 机缘所在", footer="探索秘境 <ID> · /秘境词缀 看今日天时"):
            yield r

    @filter.command(CMD_RIFT_EXPLORE, "探索秘境")
    @require_whitelist
    async def handle_rift_explore(self, event: MessageEvent, rift_id: str = "0"):
        try: rift_id_int = int(rift_id)
        except ValueError:
            yield event.plain_result("请输入正确的秘境ID！")
            return
        async for r in self.rift_handlers.handle_rift_explore(event, rift_id_int): yield r

    @filter.command(CMD_RIFT_COMPLETE, "完成秘境探索")
    @require_whitelist
    async def handle_rift_complete(self, event: MessageEvent):
        user_id = event.get_sender_id()
        success, msg, reward_data = await self.rift_mgr.finish_exploration(user_id)
        if success and reward_data:
            await self.db.ext.add_task_progress(user_id, "explore_rift", 1)
            await self._title_bump(user_id, "rift_count")
            player = await self.db.get_player_by_id(user_id)
            if player:
                has_progress, bounty_msg = await self.bounty_mgr.add_bounty_progress(player, "rift", 1)
                if has_progress: msg += bounty_msg

                # 奇遇系统：秘境归来概率触发三选一事件（25%）
                try:
                    encounter_msg = await self.encounter_mgr.maybe_trigger(player, base_chance=25)
                    if encounter_msg: msg += encounter_msg
                except Exception as e:
                    logger.warning(f"秘境奇遇触发异常: {e}")

                # 七日任务：秘境
                try:
                    await self.first_week.record_action(player, "rift")
                except Exception:
                    pass

                # 智能下一步提示
                try:
                    advise = await self.advisor.advise(player, "rift")
                    if advise: msg += advise
                except Exception:
                    pass
        yield event.plain_result(msg)

    @filter.command("提前退出", "历练/秘境中途退出，按已进行时长比例结算")
    @require_whitelist
    async def handle_early_exit(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.exit_mgr.early_exit(player)
        yield event.plain_result(msg)

    @filter.command(CMD_RIFT_EXIT, "退出秘境")
    @require_whitelist
    async def handle_rift_exit(self, event: MessageEvent):
        async for r in self.rift_handlers.handle_rift_exit(event): yield r

    # ===== 历练 =====
    @filter.command(CMD_ADVENTURE_START, "开始历练")
    @require_whitelist
    async def handle_adventure_start(self, event: MessageEvent, route: str = ""):
        async for r in self.adventure_handlers.handle_start_adventure(event, route): yield r

    @filter.command(CMD_ADVENTURE_COMPLETE, "完成历练")
    @require_whitelist
    async def handle_adventure_complete(self, event: MessageEvent):
        user_id = event.get_sender_id()
        success, msg, reward_data = await self.adventure_mgr.finish_adventure(user_id)
        if success and reward_data:
            await self.db.ext.add_task_progress(user_id, "adventure", 1)
            await self._title_bump(user_id, "adventure_count")
            # 七日任务：历练
            try:
                p_adv = await self.db.get_player_by_id(user_id)
                if p_adv:
                    await self.first_week.record_action(p_adv, "adventure")
            except Exception:
                pass
            # 宗门协作分
            try:
                if p_adv:
                    await self.sect_coop.bump_sect_progress(p_adv, 1)
            except Exception:
                pass
            player = await self.db.get_player_by_id(user_id)
            if player:
                bounty_tag = reward_data.get("bounty_tag", "adventure")
                bounty_value = reward_data.get("bounty_progress", 1)
                has_progress, bounty_msg = await self.bounty_mgr.add_bounty_progress(player, bounty_tag, bounty_value)
                if has_progress: msg += bounty_msg
                
                tutorial_msg = await self.tutorial_mgr.check_and_advance(player, "adventure")
                if tutorial_msg: msg += tutorial_msg

            # 奇遇系统：历练归来概率触发三选一事件
            try:
                encounter_msg = await self.encounter_mgr.maybe_trigger(player)
                if encounter_msg:
                    msg += encounter_msg
                    await self._title_bump(user_id, "luck_event")
            except Exception as e:
                logger.warning(f"奇遇触发异常: {e}")

            # 智能下一步提示
            try:
                advise = await self.advisor.advise(player, "adventure")
                if advise: msg += advise
            except Exception:
                pass
        yield event.plain_result(msg)

    @filter.command(CMD_ADVENTURE_STATUS, "历练状态")
    @require_whitelist
    async def handle_adventure_status(self, event: MessageEvent):
        async for r in self.adventure_handlers.handle_adventure_status(event): yield r

    @filter.command(CMD_ADVENTURE_INFO, "历练信息")
    @require_whitelist
    async def handle_adventure_info(self, event: MessageEvent):
        async for r in self.adventure_handlers.handle_adventure_info(event): yield r

    # ===== 炼丹 =====
    @filter.command(CMD_ALCHEMY_RECIPES, "丹药配方")
    @require_whitelist
    async def handle_alchemy_recipes(self, event: MessageEvent):
        async for r in self.alchemy_handlers.handle_recipes(event): yield r

    @filter.command(CMD_ALCHEMY_CRAFT, "炼制丹药")
    @require_whitelist
    async def handle_alchemy_craft(self, event: MessageEvent, pill_id: str = ""):
        user_id = event.get_sender_id()
        async for r in self.alchemy_handlers.handle_craft(event, pill_id):
            yield r
        # 任务要求"成功炼制"：失败/丹劫毁丹不计进度（结果按 user_id 隔离，取后即清）
        if self.alchemy_handlers.last_craft_success.pop(user_id, False):
            await self.db.ext.add_task_progress(user_id, "craft_pill", 1)
            await self._title_bump(user_id, "craft_count")
            if self.alchemy_handlers.last_perfect.pop(user_id, False):
                await self._title_bump(user_id, "craft_perfect")
            # 悬赏联动（craft tag）
            player = await self.db.get_player_by_id(user_id)
            if player:
                await self.bounty_mgr.add_bounty_progress(player, "craft", 1)

    # ===== 传承 =====
    @filter.command(CMD_IMPART_INFO, "传承信息")
    @require_whitelist
    async def handle_impart_info(self, event: MessageEvent):
        async for r in self.impart_handlers.handle_impart_info(event): yield r

    # ===== 道号 =====
    @filter.command(CMD_CHANGE_NICKNAME, "修改道号（100 灵石，7 天一次）")
    @require_whitelist
    async def handle_change_nickname(self, event: MessageEvent, new_name: str = ""):
        async for r in self.nickname_handler.handle_change_nickname(event, new_name): yield r

    # ===== 银行 =====
    @filter.command(CMD_BANK_INFO, "查看银行信息")
    @require_whitelist
    async def handle_bank_info(self, event: MessageEvent):
        async for r in self._collect_card(event, self.bank_handlers.handle_bank_info(event),
                                          "bank", "🏦 灵石银行", "存取 · 复利 · 贷款", footer="贷款逾期将被追杀 · 谨慎借贷"):
            yield r

    @filter.command(CMD_BANK_DEPOSIT, "存入灵石")
    @require_whitelist
    async def handle_bank_deposit(self, event: MessageEvent, amount: str = "0"):
        try: amount_int = int(amount)
        except ValueError:
            yield event.plain_result("❌ 请输入正确的数字！")
            return
        async for r in self.bank_handlers.handle_deposit(event, amount_int): yield r

    @filter.command(CMD_BANK_WITHDRAW, "取出灵石")
    @require_whitelist
    async def handle_bank_withdraw(self, event: MessageEvent, amount: str = "0"):
        try: amount_int = int(amount)
        except ValueError:
            yield event.plain_result("❌ 请输入正确的数字！")
            return
        async for r in self.bank_handlers.handle_withdraw(event, amount_int): yield r

    @filter.command(CMD_BANK_INTEREST, "领取利息")
    @require_whitelist
    async def handle_bank_interest(self, event: MessageEvent):
        async for r in self.bank_handlers.handle_claim_interest(event): yield r

    @filter.command(CMD_BANK_LOAN, "申请贷款")
    @require_whitelist
    async def handle_bank_loan(self, event: MessageEvent, amount: str = "0"):
        try: amount_int = int(amount)
        except ValueError:
            yield event.plain_result("❌ 请输入正确的数字！")
            return
        async for r in self.bank_handlers.handle_loan(event, amount_int): yield r

    @filter.command(CMD_BANK_REPAY, "偿还贷款")
    @require_whitelist
    async def handle_bank_repay(self, event: MessageEvent):
        async for r in self.bank_handlers.handle_repay(event): yield r

    @filter.command(CMD_BANK_TRANSACTIONS, "银行流水")
    @require_whitelist
    async def handle_bank_transactions(self, event: MessageEvent):
        async for r in self.bank_handlers.handle_transactions(event): yield r

    @filter.command(CMD_BANK_BREAKTHROUGH_LOAN, "申请突破贷款")
    @require_whitelist
    async def handle_bank_breakthrough_loan(self, event: MessageEvent, amount: str = "0"):
        try: amount_int = int(amount)
        except ValueError:
            yield event.plain_result("❌ 请输入正确的数字！")
            return
        async for r in self.bank_handlers.handle_breakthrough_loan(event, amount_int): yield r

    # ===== 悬赏 =====
    @filter.command(CMD_BOUNTY_LIST, "查看悬赏任务")
    @require_whitelist
    async def handle_bounty_list(self, event: MessageEvent):
        async for r in self._collect_card(event, self.bounty_handlers.handle_bounty_list(event),
                                          "bounty", "📜 悬赏令", "今日悬赏 · 童叟无欺", footer="接取悬赏 <编号> · 完成得灵石功德"):
            yield r

    @filter.command(CMD_BOUNTY_ACCEPT, "接取悬赏任务")
    @require_whitelist
    async def handle_bounty_accept(self, event: MessageEvent, bounty_id: str = "0"):
        bounty_id_int = self._safe_int(bounty_id, 0, lo=0)
        if bounty_id_int <= 0:
            yield event.plain_result("❌ 请输入正确的悬赏编号！例如：/接取悬赏 1（编号见 /悬赏令）")
            return
        async for r in self.bounty_handlers.handle_accept_bounty(event, bounty_id_int): yield r

    @filter.command(CMD_BOUNTY_STATUS, "查看悬赏状态")
    @require_whitelist
    async def handle_bounty_status(self, event: MessageEvent):
        async for r in self.bounty_handlers.handle_bounty_status(event): yield r

    @filter.command(CMD_BOUNTY_COMPLETE, "完成悬赏任务")
    @require_whitelist
    async def handle_bounty_complete(self, event: MessageEvent):
        async for r in self.bounty_handlers.handle_complete_bounty(event): yield r

    @filter.command(CMD_BOUNTY_ABANDON, "放弃悬赏任务")
    @require_whitelist
    async def handle_bounty_abandon(self, event: MessageEvent):
        async for r in self.bounty_handlers.handle_abandon_bounty(event): yield r

    # ===== 传承PK =====
    @filter.command(CMD_IMPART_CHALLENGE, "发起传承挑战")
    @require_whitelist
    async def handle_impart_challenge(self, event: MessageEvent, target: str = ""):
        async for r in self.impart_pk_handlers.handle_impart_challenge(event, target): yield r

    @filter.command(CMD_IMPART_RANKING, "查看传承排行")
    @require_whitelist
    async def handle_impart_ranking(self, event: MessageEvent):
        async for r in self.impart_pk_handlers.handle_impart_ranking(event): yield r

    # ===== 洞天福地 =====
    @filter.command(CMD_BLESSED_LAND_INFO, "查看洞天信息")
    @require_whitelist
    async def handle_blessed_land_info(self, event: MessageEvent):
        async for r in self.blessed_land_handlers.handle_blessed_land_info(event): yield r

    @filter.command(CMD_BLESSED_LAND_BUY, "购买洞天")
    @require_whitelist
    async def handle_blessed_land_buy(self, event: MessageEvent, land_type: str = "0"):
        try: land_int = int(land_type)
        except ValueError:
            yield event.plain_result("❌ 请输入正确的数字！")
            return
        async for r in self.blessed_land_handlers.handle_purchase(event, land_int): yield r

    @filter.command(CMD_BLESSED_LAND_UPGRADE, "升级洞天")
    @require_whitelist
    async def handle_blessed_land_upgrade(self, event: MessageEvent):
        async for r in self.blessed_land_handlers.handle_upgrade(event): yield r
        # 称号：洞天等级
        try:
            p1 = await self.db.get_player_by_id(event.get_sender_id())
            if p1:
                async with self.db.conn.execute("SELECT level FROM blessed_lands WHERE user_id = ?", (p1.user_id,)) as cur:
                    row = await cur.fetchone()
                if row and row[0] >= 5:
                    tmsg = await self.title_hooks.bump_value(p1, "land_level", row[0])
                    if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass

    @filter.command(CMD_BLESSED_LAND_COLLECT, "收取洞天产出")
    @require_whitelist
    async def handle_blessed_land_collect(self, event: MessageEvent):
        async for r in self.blessed_land_handlers.handle_collect(event): yield r

    @filter.command("一键升级洞天", "洞天一键升到满级（费用一次扣清）")
    @require_whitelist
    async def handle_blessed_land_upgrade_all(self, event: MessageEvent):
        async for r in self.blessed_land_handlers.handle_upgrade_all(event): yield r

    @filter.command(CMD_BLESSED_LAND_ADVANCE, "进阶洞天")
    @require_whitelist
    async def handle_blessed_land_advance(self, event: MessageEvent, target_type: str = "0"):
        try: target_int = int(target_type)
        except ValueError:
            yield event.plain_result("❌ 请输入正确的数字！")
            return
        async for r in self.blessed_land_handlers.handle_advance(event, target_int): yield r

    # ===== 灵田 =====
    @filter.command(CMD_SPIRIT_FARM_INFO, "查看灵田")
    @require_whitelist
    async def handle_spirit_farm_info(self, event: MessageEvent):
        async for r in self.spirit_farm_handlers.handle_farm_info(event): yield r

    @filter.command(CMD_SPIRIT_FARM_CREATE, "开垦灵田")
    @require_whitelist
    async def handle_spirit_farm_create(self, event: MessageEvent):
        async for r in self.spirit_farm_handlers.handle_create_farm(event): yield r

    @filter.command(CMD_SPIRIT_FARM_PLANT, "种植灵草")
    @require_whitelist
    async def handle_spirit_farm_plant(self, event: MessageEvent, herb_name: str = ""):
        async for r in self.spirit_farm_handlers.handle_plant(event, herb_name): yield r

    @filter.command(CMD_SPIRIT_FARM_HARVEST, "收获灵草")
    @require_whitelist
    async def handle_spirit_farm_harvest(self, event: MessageEvent):
        async for r in self.spirit_farm_handlers.handle_harvest(event):
            yield r
        # 真正收获成功（有成熟作物）才计任务进度
        if self.spirit_farm_handlers.last_harvest_ok.pop(event.get_sender_id(), False):
            await self.db.ext.add_task_progress(event.get_sender_id(), "harvest", 1)
            await self._title_bump(event.get_sender_id(), "harvest_count")

    @filter.command(CMD_SPIRIT_FARM_UPGRADE, "升级灵田")
    @require_whitelist
    async def handle_spirit_farm_upgrade(self, event: MessageEvent):
        async for r in self.spirit_farm_handlers.handle_upgrade_farm(event): yield r

    # ===== v7.4 种子商店（种子＝材料本体，万物可种）=====
    @filter.command(CMD_SEED_SHOP, "种子商店：查看/购买可种种子")
    @require_whitelist
    async def handle_seed_shop(self, event: MessageEvent, arg: str = ""):
        async for r in self.spirit_farm_handlers.handle_seed_shop(event, arg): yield r

    @filter.command(CMD_BUY_SEED, "买种子 <材料名> [数量]")
    @require_whitelist
    async def handle_buy_seed(self, event: MessageEvent, arg: str = ""):
        async for r in self.spirit_farm_handlers.handle_buy_seed(event, arg): yield r

    # ===== 双修 =====
    @filter.command(CMD_DUAL_CULT_REQUEST, "发起双修")
    @require_whitelist
    async def handle_dual_cult_request(self, event: MessageEvent, target: str = ""):
        async for r in self.dual_cult_handlers.handle_dual_request(event, target): yield r

    @filter.command(CMD_DUAL_CULT_ACCEPT, "接受双修")
    @require_whitelist
    async def handle_dual_cult_accept(self, event: MessageEvent):
        async for r in self.dual_cult_handlers.handle_accept(event): yield r

    @filter.command(CMD_DUAL_CULT_REJECT, "拒绝双修")
    @require_whitelist
    async def handle_dual_cult_reject(self, event: MessageEvent):
        async for r in self.dual_cult_handlers.handle_reject(event): yield r

    # ===== 灵眼 =====
    @filter.command(CMD_SPIRIT_EYE_INFO, "查看灵眼")
    @require_whitelist
    async def handle_spirit_eye_info(self, event: MessageEvent):
        async for r in self.spirit_eye_handlers.handle_spirit_eye_info(event): yield r

    @filter.command(CMD_SPIRIT_EYE_CLAIM, "抢占灵眼")
    @require_whitelist
    async def handle_spirit_eye_claim(self, event: MessageEvent, eye_id: str = "0"):
        eye_id_int = self._safe_int(eye_id, 0, lo=0)
        if eye_id_int <= 0:
            yield event.plain_result("❌ 请输入正确的灵眼编号！例如：/抢占灵眼 1（编号见 /灵眼信息）")
            return
        async for r in self.spirit_eye_handlers.handle_claim(event, eye_id_int): yield r

    @filter.command(CMD_SPIRIT_EYE_COLLECT, "收取灵眼产出")
    @require_whitelist
    async def handle_spirit_eye_collect(self, event: MessageEvent):
        async for r in self.spirit_eye_handlers.handle_collect(event): yield r

    @filter.command(CMD_SPIRIT_EYE_RELEASE, "释放灵眼")
    @require_whitelist
    async def handle_spirit_eye_release(self, event: MessageEvent):
        async for r in self.spirit_eye_handlers.handle_release(event): yield r

    # ===== v6.1 日常任务 =====
    @filter.command("任务榜", "查看日常任务")
    @require_whitelist
    async def handle_task_board(self, event: MessageEvent):
        async for r in self._collect_card(event, self.daily_task_handlers.handle_task_board(event),
                                          "task", "📋 任务榜", "今日随机任务", footer="接取任务 <黄/玄/地/天> · 完成领奖"):
            yield r

    @filter.command("接取任务", "接取日常任务")
    @require_whitelist
    async def handle_accept_task(self, event: MessageEvent, level: str = ""):
        async for r in self.daily_task_handlers.handle_accept_task(event, level): yield r

    @filter.command("领取任务奖励", "领取日常任务奖励")
    @require_whitelist
    async def handle_claim_reward(self, event: MessageEvent):
        async for r in self.daily_task_handlers.handle_claim_reward(event): yield r

    # ===== v6.1 动态世界Boss =====
    @filter.command("挑战世界Boss", "参与全服世界Boss讨伐")
    @require_whitelist
    async def handle_challenge_world_boss(self, event: MessageEvent):
        user_id = event.get_sender_id()
        async for r in self.world_boss_handlers.handle_challenge(event): yield r
        # 挑战成功（真正打出伤害）计入 boss_damage 任务进度（结果按 user_id 隔离）
        if self.world_boss_mgr.last_challenge_ok.pop(user_id, False):
            await self.db.ext.add_task_progress(user_id, "boss_damage", 1)
            # 悬赏联动（boss_damage/tide tag）
            player = await self.db.get_player_by_id(user_id)
            if player:
                await self.bounty_mgr.add_bounty_progress(player, "boss_damage", 1)
                await self.bounty_mgr.add_bounty_progress(player, "tide", 1)
        # 击杀结算全服广播（排名奖励公示）
        settle_msg = self.world_boss_mgr.last_settle_msg.pop(user_id, None)
        if settle_msg:
            await self._broadcast_world_boss_spawn(settle_msg)
        # 血量里程碑播报
        milestone = self.world_boss_mgr.last_milestone_msg.pop(user_id, None)
        if milestone:
            await self._broadcast_world_boss_spawn(milestone)

    @filter.command("世界Boss状态", "查看动态世界Boss信息")
    @require_whitelist
    async def handle_query_world_boss(self, event: MessageEvent):
        async for r in self.world_boss_handlers.handle_query(event): yield r
            
    # ===== v6.1 洞府掠夺 =====
    @filter.command("开启护府", "使用护府令保护洞天")
    @require_whitelist
    async def handle_use_shield(self, event: MessageEvent):
        async for r in self.robbery_handlers.handle_use_shield(event): yield r

    @filter.command("潜入洞府", "潜入他人洞府偷窃")
    @require_whitelist
    async def handle_rob(self, event: MessageEvent, target: str = ""):
        async for r in self.robbery_handlers.handle_rob(event, target): yield r

    # ===== v6.1 飞升转生 =====
    @filter.command("飞升", "达到最高境界后飞升转生（可附加装备名封印为传家宝）")
    @require_whitelist
    async def handle_reincarnate(self, event: MessageEvent, heirloom_name: str = ""):
        before = None
        p0 = await self.db.get_player_by_id(event.get_sender_id())
        if p0: before = p0.reincarnation_count
        async for r in self.reinc_handlers.handle_reincarnate(event, heirloom_name):
            yield r
        # 称号：转生次数（飞升后 count+1）
        try:
            p1 = await self.db.get_player_by_id(event.get_sender_id())
            if p1 and before is not None and p1.reincarnation_count > before:
                tmsg = await self.title_hooks.bump_value(p1, "reincarnation", p1.reincarnation_count)
                if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass

    @filter.command("解封传家宝", "达到筑基期后解封转生前的装备")
    @require_whitelist
    async def handle_unseal_heirloom(self, event: MessageEvent):
        async for r in self.reinc_handlers.handle_unseal(event):
            yield r

    @filter.command("仙缘商店", "查看转生永久加成")
    @require_whitelist
    async def handle_fate_shop(self, event: MessageEvent):
        async for r in self.reinc_handlers.handle_fate_shop(event): yield r

    # ===== 新增：仙缘兑换 =====
    @filter.command("仙缘兑换", "购买仙缘商店的永久加成")
    @require_whitelist
    async def handle_fate_exchange(self, event: MessageEvent, item_id: str = "0"):
        async for r in self.reinc_handlers.handle_fate_exchange(event, item_id):
            yield r

    # ===== v6.1 真·一键日常 =====
    @filter.command("一键日常", "自动完成签到/收菜等挂机操作")
    @require_whitelist
    async def handle_daily_helper(self, event: MessageEvent):
        user_id = event.get_sender_id()
        player = await self.db.get_player_by_id(user_id)
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途，请先发送「我要修仙」。")
            return

        # 检查是否处于忙碌状态
        user_cd = await self.db.ext.get_user_cd(user_id)
        if user_cd and user_cd.type != UserStatus.IDLE:
            status_name = UserStatus.get_name(user_cd.type)
            # v7.0：附带该状态的结束指令（配合回复里的动态退出按钮）
            try:
                _info = await _state_actions.state_exit_info(self.db, user_id)
                _hint = _state_actions.busy_hint_text(_info)
            except Exception:
                _hint = "💡 可使用「我的信息」「签到」「银行」等基础指令。"
            yield event.plain_result(
                f"❌ 道友当前正「{status_name}」，无法分心打理日常。\n{_hint}")
            return

        details = []
        has_any_action = False

        # 1. 签到
        today = datetime.now().strftime("%Y-%m-%d")
        if player.last_check_in_date != today:
            check_in_gold_min = self.config.get("VALUES", {}).get("CHECK_IN_GOLD_MIN", 50)
            check_in_gold_max = self.config.get("VALUES", {}).get("CHECK_IN_GOLD_MAX", 500)
            check_in_gold = random.randint(check_in_gold_min, check_in_gold_max)
            player.gold += check_in_gold
            player.last_check_in_date = today
            details.append(f"✅ 签到成功，获得 {check_in_gold} 灵石")
            
            # ===== 节日判定 =====
            festival = self.player_handler._get_today_festival()
            if festival:
                player.gold += festival["gold"]
                player.experience += festival["exp"]
                item_name = festival.get("item")
                item_count = festival.get("item_count", 1)
                if item_name:
                    await self.storage_ring_mgr.store_item(player, item_name, item_count, silent=True)
                
                details.append(f"🎊 今天是【{festival['name']}】，额外获得 {festival['gold']} 灵石、{festival['exp']} 修为及恩赐物品！")
            # ======================
            
            await self.db.ext.add_task_progress(user_id, "check_in", 1)
            has_any_action = True
            # 签到改动立即落库，防止后续子系统未触发 update_player 时被结尾覆盖丢失
            await self.db.update_player(player)

        # 2. 银行利息
        try:
            bank_data = await self.db.ext.get_bank_account(user_id)
            if bank_data and bank_data["balance"] > 0:
                success, msg = await self.bank_mgr.claim_interest(player)
                if success:
                    details.append("🏦 银行利息已领取")
                    has_any_action = True
        except Exception as e: logger.warning(f"一键日常-银行利息异常: {e}")

        # 3. 洞天福地
        try:
            success, msg = await self.blessed_land_mgr.collect_income(player)
            if success:
                details.append("🏔️ 洞天产出已收取")
                has_any_action = True
        except Exception as e: logger.warning(f"一键日常-洞天异常: {e}")

        # 4. 灵田
        try:
            success, msg = await self.spirit_farm_mgr.harvest(player)
            if success:
                details.append("🌾 灵田已收获")
                has_any_action = True
        except Exception as e: logger.warning(f"一键日常-灵田异常: {e}")

        # 5. 灵眼
        try:
            success, msg = await self.spirit_eye_mgr.collect_spirit_eye(player)
            if success:
                details.append("👁️ 灵眼产出已收取")
                has_any_action = True
        except Exception as e: logger.warning(f"一键日常-灵眼异常: {e}")

        if not has_any_action:
            yield event.plain_result("✨ 你今日的日常打理得井井有条，目前没有可以一键收取的东西。")
            return

        # 仅用于展示最新数值；各子系统已各自持久化，这里不再回写避免用陈旧对象覆盖
        player = await self.db.get_player_by_id(user_id)

        reply_msg = "🪄 【一键日常】托管完成！\n"
        reply_msg += "━━━━━━━━━━━━━━━\n"
        reply_msg += "\n".join(details)
        reply_msg += "\n━━━━━━━━━━━━━━━\n"
        reply_msg += f"💰 当前持有灵石：{player.gold:,}\n"
        reply_msg += f"📈 当前修为：{player.experience:,}"
        
        yield event.plain_result(reply_msg)

    # ===== v6.1 解卡 =====
    @filter.command("解卡", "强制重置卡死状态")
    @require_whitelist
    async def handle_force_unlock(self, event: MessageEvent):
        async for r in self.misc_handler.handle_force_unlock(event): yield r

    # ===== v6.2 赌石与黑市 =====
    @filter.command("切原石", "花费灵石赌石")
    @require_whitelist
    async def handle_cut_stone(self, event: MessageEvent, count: str = "1"):
        async for r in self.gamble_handlers.handle_cut_stone(event, count): yield r

    @filter.command("黑市", "查看今日黑市")
    @require_whitelist
    async def handle_market(self, event: MessageEvent):
        async for r in self.gamble_handlers.handle_market(event): yield r

    @filter.command("黑市购买", "从黑市购买商品")
    @require_whitelist
    async def handle_buy_market(self, event: MessageEvent, index: str = "0"):
        async for r in self.gamble_handlers.handle_buy_market(event, index): yield r

    # ===== v6.3 炼器与洗练 =====
    @filter.command("强化", "消耗强化石提升炼器等级")
    @require_whitelist
    async def handle_enhance(self, event: MessageEvent):
        async for r in self.forge_handlers.handle_enhance(event): yield r

    @filter.command("洗练", "消耗洗练石重置装备词条")
    @require_whitelist
    async def handle_wash(self, event: MessageEvent):
        async for r in self.forge_handlers.handle_wash(event): yield r

    # ===== v6.4 天魔入侵 =====
    @filter.command("开启天魔入侵", "管理员开启活动")
    @require_whitelist
    async def handle_demon_start(self, event: MessageEvent, hours: str = "24"):
        if not self._check_boss_admin(event):
            yield event.plain_result("❌ 你没有权限！")
            return
        async for r in self.demon_handlers.handle_start(event, hours): yield r

    @filter.command("查验天魔", "查验某人是否为天魔")
    @require_whitelist
    async def handle_demon_catch(self, event: MessageEvent, target: str = ""):
        got_it = False
        async for r in self.demon_handlers.handle_catch(event, target):
            # v3.25.5 修复：yield 出的是 MessageEventResult 而非 str，原 isinstance 判断永假，
            # 导致"揪出天魔"称号永不触发
            text = self._res_text(r)
            if "降妖除魔" in text or "最后一名天魔" in text:
                got_it = True
            yield r
        # 称号：揪出天魔
        try:
            if got_it:
                tmsg = await self._title_bump(event.get_sender_id(), "demon_catch")
                if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass

    @filter.command("天魔状态", "查看当前活动状态")
    @require_whitelist
    async def handle_demon_status(self, event: MessageEvent):
        async for r in self.demon_handlers.handle_status(event): yield r

    # ===== v6.5 灵兽系统 =====
    @filter.command("我的灵兽", "查看当前携带的灵兽")
    @require_whitelist
    async def handle_my_pet(self, event: MessageEvent):
        async for r in self.pet_handlers.handle_my_pet(event): yield r

    @filter.command("孵化灵兽", "契约一只新灵兽")
    @require_whitelist
    async def handle_adopt_pet(self, event: MessageEvent, pet_name: str = ""):
        async for r in self.pet_handlers.handle_adopt(event, pet_name): yield r

    @filter.command("喂养灵兽", "消耗资源提升灵兽等级")
    @require_whitelist
    async def handle_feed_pet(self, event: MessageEvent):
        before = None
        p0 = await self.db.get_player_by_id(event.get_sender_id())
        if p0:
            pet0 = await self.pet_mgr.get_pet(p0.user_id)
            before = pet0["level"] if pet0 else 0
        async for r in self.pet_handlers.handle_feed(event): yield r
        # 称号：灵兽等级
        try:
            p1 = await self.db.get_player_by_id(event.get_sender_id())
            pet1 = await self.pet_mgr.get_pet(p1.user_id) if p1 else None
            if pet1 and before is not None and pet1["level"] > before:
                tmsg = await self.title_hooks.bump_value(p1, "pet_level", pet1["level"])
                if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass

    # ===== v6.5.1 新增：放生与吞噬 =====
    @filter.command("一键喂养灵兽", "喂到本级升满（升 1 级），不用连点")
    @require_whitelist
    async def handle_feed_all_pet(self, event: MessageEvent):
        before = None
        p0 = await self.db.get_player_by_id(event.get_sender_id())
        if p0:
            pet0 = await self.pet_mgr.get_pet(p0.user_id)
            before = pet0["level"] if pet0 else 0
        async for r in self.pet_handlers.handle_feed_all(event): yield r
        try:
            p1 = await self.db.get_player_by_id(event.get_sender_id())
            pet1 = await self.pet_mgr.get_pet(p1.user_id) if p1 else None
            if pet1 and before is not None and pet1["level"] > before:
                tmsg = await self.title_hooks.bump_value(p1, "pet_level", pet1["level"])
                if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass

    @filter.command("灵兽换养", "切换出战灵兽（各只等级/经验保留）")
    @require_whitelist
    async def handle_swap_pet(self, event: MessageEvent, arg: str = ""):
        async for r in self.pet_handlers.handle_swap_pet(event, arg): yield r

    @filter.command("灵兽转移等级", "把一只灵兽的等级转给另一只（每日限次）")
    @require_whitelist
    async def handle_transfer_pet(self, event: MessageEvent, arg: str = ""):
        async for r in self.pet_handlers.handle_transfer_pet(event, arg): yield r

    @filter.command("放生灵兽", "放生当前出战灵兽，腾出栏位")
    @require_whitelist
    async def handle_release_pet(self, event: MessageEvent):
        async for r in self.pet_handlers.handle_release(event): yield r

    @filter.command("吞噬灵兽", "吞噬当前灵兽，返还部分资源")
    @require_whitelist
    async def handle_devour_pet(self, event: MessageEvent):
        async for r in self.pet_handlers.handle_devour(event): yield r

    # ===== v6.6 宗门大比 =====
    @filter.command("开启宗门大比", "管理员开启活动")
    @require_whitelist
    async def handle_start_sect_battle(self, event: MessageEvent):
        if not self._check_boss_admin(event):
            yield event.plain_result("❌ 你没有权限！")
            return
        success, msg = await self.sect_mgr.start_sect_battle()
        yield event.plain_result(msg)

    @filter.command("结束宗门大比", "管理员结束活动")
    @require_whitelist
    async def handle_end_sect_battle(self, event: MessageEvent):
        if not self._check_boss_admin(event):
            yield event.plain_result("❌ 你没有权限！")
            return
        success, msg = await self.sect_mgr.end_sect_battle()
        yield event.plain_result(msg)

    @filter.command("大比切磋", "受天道压制的宗门PVP")
    @require_whitelist
    async def handle_sect_battle(self, event: MessageEvent, target: str = ""):
        async for r in self.sect_handlers.handle_sect_battle(event, target): yield r

    # ===== v6.7 交易坊市 =====
    @filter.command("坊市", "查看玩家交易坊市")
    @require_whitelist
    async def handle_market_list(self, event: MessageEvent):
        async for r in self.auction_handlers.handle_list(event): yield r

    @filter.command("坊市上架", "上架物品到坊市")
    @require_whitelist
    async def handle_market_sell(self, event: MessageEvent, args: str = ""):
        async for r in self.auction_handlers.handle_list_item(event, args): yield r

    @filter.command("坊市购买", "购买坊市物品")
    @require_whitelist
    async def handle_market_buy(self, event: MessageEvent, auction_id: str = "0"):
        async for r in self.auction_handlers.handle_buy(event, auction_id): yield r

    @filter.command("坊市下架", "下架坊市物品")
    @require_whitelist
    async def handle_market_cancel(self, event: MessageEvent, auction_id: str = "0"):
        async for r in self.auction_handlers.handle_cancel(event, auction_id): yield r

    # ===== v6.8 灵田扩展：施肥与杂交 =====
    @filter.command("施肥", "消耗灵石恢复灵田肥力")
    @require_whitelist
    async def handle_fertilize(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途，请先发送「我要修仙」。")
            return
        success, msg = await self.spirit_farm_mgr.fertilize(player)
        yield event.plain_result(msg)

    @filter.command("杂交", "将两种灵草杂交出新品种")
    @require_whitelist
    async def handle_hybridize(self, event: MessageEvent, herb_a: str = "", herb_b: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途，请先发送「我要修仙」。")
            return
        success, msg = await self.spirit_farm_mgr.hybridize(player, herb_a, herb_b)
        yield event.plain_result(msg)

    # ===== v6.8 储物戒空间附魔 =====
    @filter.command("储物戒附魔", "消耗空间石永久扩充储物戒容量")
    @require_whitelist
    async def handle_ring_enchant(self, event: MessageEvent, stones: str = "1"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途，请先发送「我要修仙」。")
            return
        try:
            stone_count = int(stones)
        except ValueError:
            yield event.plain_result("❌ 请输入有效的空间石数量，例如：/储物戒附魔 2")
            return
        success, msg = await self.storage_ring_mgr.enchant_ring(player, stone_count)
        yield event.plain_result(msg)

    # ===== v6.8 押镖与劫道 =====
    @filter.command("押镖", "接一趟灵石镖（期间可被劫镖）")
    @require_whitelist
    async def handle_start_escort(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途，请先发送「我要修仙」。")
            return
        user_cd = await self.db.ext.get_user_cd(player.user_id)
        if user_cd and user_cd.type != UserStatus.IDLE:
            from .models_extended import UserStatus as _US
            yield event.plain_result(f"❌ 你当前正{_US.get_name(user_cd.type)}，无法押镖！")
            return
        success, msg, _ = await self.escort_mgr.start_escort(player)
        if success:
            player_name = player.user_name or "无名道友"
            await self._broadcast_world_boss_spawn(
                f"🛡️ 修士【{player_name}】接下了一趟灵石镖，正行走于官道之上...\n"
                f"💡 可消耗【迷神香】发送 /劫镖 @此人 截取镖银！"
            )
        yield event.plain_result(msg)

    @filter.command("完成押镖", "押镖时间结束后结算镖银")
    @require_whitelist
    async def handle_finish_escort(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.escort_mgr.finish_escort(player)
        if success:
            await self.db.ext.add_task_progress(player.user_id, "escort", 1)
            await self._title_bump(player.user_id, "escort_count")
            has_progress, bounty_msg = await self.bounty_mgr.add_bounty_progress(player, "escort", 1)
            if has_progress: msg += bounty_msg
        yield event.plain_result(msg)

    @filter.command("放弃押镖", "扔下镖车跑路（无收益）")
    @require_whitelist
    async def handle_quit_escort(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.escort_mgr.quit_escort(player)
        yield event.plain_result(msg)

    @filter.command("劫镖", "消耗迷神香截取他人镖银（强制PVP）")
    @require_whitelist
    async def handle_rob_escort(self, event: MessageEvent, target: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        target_id = await self._extract_at_target(event, target)
        if not target_id:
            yield event.plain_result(
                "❌ 未识别到目标！请 @对方。\n"
                "用法：/劫镖 @道友（消耗迷神香×1，10分钟冷却）"
            )
            return
        success, msg = await self.escort_mgr.rob_escort(player, target_id)
        yield event.plain_result(msg)
        # 称号：业力（劫镖为恶）
        try:
            p2 = await self.db.get_player_by_id(event.get_sender_id())
            if p2 and (p2.karma or 0) < 0:
                tmsg = await self.title_hooks.bump_value(p2, "karma_neg", p2.karma)
                if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass

    # ===== v6.8 奇遇选择 =====
    @filter.command("奇遇选择", "对当前奇遇事件做出抉择")
    @require_whitelist
    async def handle_encounter_choice(self, event: MessageEvent, choice: str = "0"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        try:
            choice_int = int(choice)
        except ValueError:
            yield event.plain_result("❌ 请输入选项编号，例如：/奇遇选择 1")
            return
        success, msg = await self.encounter_mgr.resolve_choice(player, choice_int)
        yield event.plain_result(msg)

    # ===== v6.10 功德因果 =====
    @filter.command("行善", "捐献灵石积累功德（每日一次）")
    @require_whitelist
    async def handle_do_good(self, event: MessageEvent):
        import time as _time
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        today = _time.strftime("%Y-%m-%d")
        key = f"dogood_{player.user_id}"
        last = await self.db.ext.get_system_config(key)
        if last == today:
            yield event.plain_result("❌ 你今日已经行过善了，明日再来。")
            return
        cost = 2000
        if player.gold < cost:
            yield event.plain_result(f"❌ 行善需要捐献 {cost:,} 灵石（为贫苦散修购置丹药）。")
            return
        # v3.26.0：条件原子扣款 + 功德原子累加（不再整行覆写快照）
        cursor = await self.db.conn.execute(
            "UPDATE players SET gold = gold - ? WHERE user_id = ? AND gold >= ?",
            (cost, player.user_id, cost)
        )
        await self.db.conn.commit()
        if cursor.rowcount == 0:
            yield event.plain_result(f"❌ 行善需要捐献 {cost:,} 灵石（为贫苦散修购置丹药）。")
            return
        await self.db.conn.execute(
            "UPDATE players SET karma = karma + 1 WHERE user_id = ?", (player.user_id,)
        )
        await self.db.conn.commit()
        player.karma = (getattr(player, "karma", 0) or 0) + 1
        await self.db.ext.set_system_config(key, today)
        # 称号：功德
        try:
            tmsg = await self.title_hooks.bump_value(player, "karma", player.karma)
            if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass
        # 七日任务：行善
        try:
            await self.first_week.record_action(player, "good")
        except Exception:
            pass
        yield event.plain_result(
            "🪷 行善积德！\n"
            "━━━━━━━━━━━━━━━\n"
            f"你捐献 {cost:,} 灵石济困扶危。\n"
            f"功德 +1（当前功德 {player.karma}）\n"
            "✨ 功德可提升奇遇概率与突破成功率\n"
            "🌑 而偷窃、劫镖会积累业力，反向影响突破"
        )

    # ===== v6.10 丹炉系统 =====
    @filter.command("升级丹炉", "消耗灵石升级丹炉（每级炼丹成功率+3%）")
    @require_whitelist
    async def handle_upgrade_furnace(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.alchemy_mgr.upgrade_furnace(player)
        yield event.plain_result(msg)
        # 称号：五品炉神
        try:
            if success and self.alchemy_mgr.get_furnace_level(player) >= 5:
                tmsg = await self.title_hooks.bump_value(player, "furnace_max", 5)
                if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass

    # ===== v6.10 洞天装修 =====
    @filter.command("洞天装修", "购买家具布置洞天")
    @require_whitelist
    async def handle_buy_furniture(self, event: MessageEvent, name: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not name.strip():
            name = ""  # 走底层的家具清单展示
        success, msg = await self.blessed_land_mgr.buy_furniture(player, name.strip())
        yield event.plain_result(msg)

    # ===== v6.10 宗门建筑 =====
    @filter.command("宗门建筑", "查看宗门建筑")
    @require_whitelist
    async def handle_sect_buildings(self, event: MessageEvent):
        success, msg = await self.sect_mgr.show_buildings(event.get_sender_id())
        yield event.plain_result(msg)

    @filter.command("升级建筑", "升级宗门建筑（宗主/长老，消耗宗门资金）")
    @require_whitelist
    async def handle_upgrade_building(self, event: MessageEvent, name: str = ""):
        if not name.strip():
            # 空参时先展示建筑面板
            success, msg = await self.sect_mgr.show_buildings(event.get_sender_id())
            if not success:
                yield event.plain_result(msg)
            else:
                yield event.plain_result(msg + "\n\n💡 升级请输入：/升级建筑 <建筑名>")
            return
        success, msg = await self.sect_mgr.upgrade_building(event.get_sender_id(), name.strip())
        yield event.plain_result(msg)

    # ===== v6.10 生活职业 =====
    @filter.command("选择生活职业", "选择专精：炼器师/符箓师/阵法师")
    @require_whitelist
    async def handle_choose_life_skill(self, event: MessageEvent, skill: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.life_skill_mgr.choose_skill(player, skill.strip())
        yield event.plain_result(msg)
    @filter.command("制符", "符箓师每日免费绘制一张引雷符")
    @require_whitelist
    async def handle_draw_talisman(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.life_skill_mgr.daily_talisman(player)
        yield event.plain_result(msg)

    # ===== v6.10 魔潮天灾 =====
    @filter.command("开启魔潮", "管理员开启全服天灾事件")
    @require_whitelist
    async def handle_start_tide(self, event: MessageEvent, hours: str = "12"):
        if not self._check_boss_admin(event):
            yield event.plain_result("❌ 你没有权限！")
            return
        try:
            h = max(1, min(48, int(hours)))
        except ValueError:
            h = 12
        success, msg = await self.calamity_mgr.start_tide(h)
        if success:
            await self._broadcast_world_boss_spawn(msg)
        yield event.plain_result(msg)

    @filter.command("魔潮状态", "查看魔潮抵御进度")
    @require_whitelist
    async def handle_tide_status(self, event: MessageEvent):
        yield event.plain_result(await self.calamity_mgr.get_status())

    @filter.command("抵御魔潮", "捐献灵石抵御魔潮")
    @require_whitelist
    async def handle_resist_tide(self, event: MessageEvent, amount: str = "0"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        try:
            amt = int(amount)
        except ValueError:
            yield event.plain_result("❌ 请输入正确的灵石数量，例如：/抵御魔潮 5000")
            return
        success, msg = await self.calamity_mgr.resist(player, amt)
        if "成功抵御" in msg:
            await self._broadcast_world_boss_spawn(msg)
        yield event.plain_result(msg)
        # 称号：魔潮抵御次数
        try:
            if success and "捐献成功" in msg:
                tmsg = await self._title_bump(event.get_sender_id(), "tide_resist")
                if tmsg: yield event.plain_result(tmsg)
        except Exception:
            pass

    # ===== v6.11 管理员工具 =====
    # ===== v6.14 季节系统 =====
    @filter.command("季节", "查看当前灵田季节与加成")
    @require_whitelist
    async def handle_season_info(self, event: MessageEvent):
        from .managers.spirit_farm_manager import SEASON_EFFECTS, get_current_season_index
        season = SEASON_EFFECTS[get_current_season_index()]
        idx = get_current_season_index()
        order = ["春", "夏", "秋", "冬"]
        lines = [
            f"{season['icon']} 当前季节：【{season['name']}】",
            "━━━━━━━━━━━━━━━",
            season["desc"],
            "━━━━━━━━━━━━━━━",
            "四季轮转表：",
            "  🌱 春·生发：生长+33%，产量+10%",
            "  ☀️ 夏·炎灼：阳性灵草（火焰花/血灵草）生长+33%",
            "  🍂 秋·丰收：全灵草产量+25%",
            "  ❄️ 冬·蛰藏：生长放缓50%，冰心草不受影响",
            "━━━━━━━━━━━━━━━",
            f"季节按现实时间每约一周自动轮转（当前：{order[idx]}季）",
            "💡 发送 /种植 <灵草名> 把握季节加成",
        ]
        yield event.plain_result("\n".join(lines))

    # ===== v6.13 化身托管 =====
    @filter.command("激活化身", "消耗化身傀儡，30天内闭关收益+20%")
    @require_whitelist
    async def handle_activate_avatar(self, event: MessageEvent):
        import json as _json
        import time as _time
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return

        try:
            bonus = _json.loads(player.permanent_bonus) if player.permanent_bonus else {}
        except Exception:
            bonus = {}
        avatar_until = int(bonus.get("avatar_until", 0))
        if avatar_until > int(_time.time()):
            days = (avatar_until - int(_time.time())) // 86400
            yield event.plain_result(f"❌ 你的化身仍在行功中（剩余约 {days} 天），无需重复激活。")
            return

        if not self.storage_ring_mgr.has_item(player, "化身傀儡", 1):
            yield event.plain_result(
                "❌ 你的储物戒中没有【化身傀儡】。\n"
                "💡 化身傀儡为天阶稀有物品，可留意百宝阁刷新。"
            )
            return

        success, msg = await self.storage_ring_mgr.retrieve_item(player, "化身傀儡", 1)
        if not success:
            yield event.plain_result(f"❌ 消耗化身傀儡失败：{msg}")
            return

        # retrieve 已同步物品数据到 player；保留其他加成，写入 avatar_until
        try:
            bonus = _json.loads(player.permanent_bonus) if player.permanent_bonus else {}
        except Exception:
            bonus = {}
        bonus["avatar_until"] = int(_time.time()) + 30 * 86400
        player.permanent_bonus = _json.dumps(bonus, ensure_ascii=False)
        await self.db.update_player(player)

        yield event.plain_result(
            "🤖 化身激活成功！\n"
            "━━━━━━━━━━━━━━━\n"
            "你以秘法唤醒化身傀儡，它将替你昼夜行功。\n"
            "⏳ 有效期：30 天\n"
            "📈 效果：闭关收益 +20%（与其他加成叠加）\n"
            "消耗：化身傀儡 x1"
        )

    # ===== v6.16 炼丹火候 =====
    @filter.command("火候", "炼丹时选择火候（猛火/文火/守中）")
    @require_whitelist
    async def handle_fire_control(self, event: MessageEvent, choice: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not choice.strip():
            yield event.plain_result(
                "🔥 火候选择\n"
                "━━━━━━━━━━━━━━━\n"
                "  [1] 猛火急攻 —— 成功率-8%，极品概率大增\n"
                "  [2] 文火慢煨 —— 成功率+6%，难出极品\n"
                "  [3] 控火守中 —— 一切如常\n"
                "━━━━━━━━━━━━━━━\n"
                "💡 先 /炼丹 <ID> 投料，再 /火候 <编号>；开炉时再 /炼丹 <同一ID>"
            )
            return
        success, msg = await self.alchemy_mgr.set_fire_choice(event.get_sender_id(), choice.strip())
        yield event.plain_result(msg)

    # ===== v6.16 仙界日历 =====
    @filter.command("仙界日历", "查看季节与全服事件预告")
    @require_whitelist
    async def handle_calendar(self, event: MessageEvent):
        yield event.plain_result(await self.calamity_mgr.get_calendar())

    # ===== v6.16 NPC道侣（仙灵结缘）=====
    @filter.command("仙灵结缘", "查看仙灵名单或与仙灵结为道侣")
    @require_whitelist
    async def handle_spirit_bond(self, event: MessageEvent, name: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not name.strip():
            yield event.plain_result(await self.social_mgr.list_companions())
            return
        success, msg = await self.social_mgr.bond_companion(player, name.strip())
        yield event.plain_result(msg)

    @filter.command("仙灵共修", "每日与仙灵道侣共修（修为+情缘）")
    @require_whitelist
    async def handle_spirit_commune(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.social_mgr.daily_commune(player)
        yield event.plain_result(msg)

    @filter.command("仙灵解除", "与仙灵解除道侣关系（情缘清零）")
    @require_whitelist
    async def handle_spirit_break(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.social_mgr.break_companion(player)
        yield event.plain_result(msg)

    @filter.command("仙灵代收", "仙灵道侣代收洞天闲置产出（消耗1情缘）")
    @require_whitelist
    async def handle_spirit_collect(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        success, msg = await self.social_mgr.companion_collect_land(player)
        yield event.plain_result(msg)

    # ===== v6.16 师徒系统 =====
    @filter.command("拜师", "拜高境界道友为师")
    @require_whitelist
    async def handle_take_master(self, event: MessageEvent, target: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        master_id = await self._extract_at_target(event, target)
        if not master_id:
            yield event.plain_result(
                "🎓【拜师系统】\n"
                "━━━━━━━━━━━━━━━\n"
                "📌 用法：/拜师 @高境界道友\n"
                "📌 条件：对方境界须高于你 5 级，且门下未满（2人）\n"
                "💰 收益：弟子突破时师父得师德点；出师双方获大礼\n"
                "📍 出师：弟子达筑基期后，师父发 /出师 @弟子\n"
                "━━━━━━━━━━━━━━━\n"
                "💡 师父也可随时 /师徒 查看门下弟子情况"
            )
            return
        success, msg = await self.social_mgr.take_as_disciple(player, master_id)
        yield event.plain_result(msg)

    @filter.command("出师", "为达到筑基的弟子举办出师礼（师父操作）")
    @require_whitelist
    async def handle_graduate(self, event: MessageEvent, target: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        disciple_id = await self._extract_at_target(event, target)
        if not disciple_id:
            yield event.plain_result("用法：/出师 @你的弟子（弟子需达筑基期）")
            return
        success, msg = await self.social_mgr.graduate_disciple(player, disciple_id)
        yield event.plain_result(msg)

    @filter.command("逐出师门", "将弟子逐出师门（师父操作）")
    @require_whitelist
    async def handle_dismiss(self, event: MessageEvent, target: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        disciple_id = await self._extract_at_target(event, target)
        if not disciple_id:
            yield event.plain_result("用法：/逐出师门 @你的弟子")
            return
        success, msg = await self.social_mgr.dismiss_disciple(player, disciple_id)
        yield event.plain_result(msg)

    @filter.command("师徒", "查看我的师徒关系与师德点")
    @require_whitelist
    async def handle_master_info(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.social_mgr.my_master_info(player))

    @filter.command("师德兑换", "用师德点兑换奖励")
    @require_whitelist
    async def handle_virtue_redeem(self, event: MessageEvent, item_id: str = "0"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        try:
            idx = int(item_id)
        except ValueError:
            idx = 0
        goods_cost_ref = 0
        try:
            _shop = {1: 80, 2: 150, 3: 300}
            goods_cost_ref = _shop.get(idx, 0)
        except Exception:
            pass
        success, msg = await self.social_mgr.redeem_virtue(player, idx)
        if success and msg.startswith("__NEED_STORE__"):
            # 物品类奖励：存入储物戒；失败退还师德
            _, payload = msg.split("__NEED_STORE__", 1)
            item_name, count, note = payload.split("|", 2)
            ok, smsg = await self.storage_ring_mgr.store_item(player, item_name, int(count), silent=True)
            if ok:
                yield event.plain_result(f"✅ {note}，【{item_name}】x{count} 已存入储物戒")
            else:
                player.virtue_points = getattr(player, "virtue_points", 0) + goods_cost_ref
                await self.db.update_player(player)
                yield event.plain_result(
                    f"❌ 兑换失败：储物戒已满（{smsg}）\n"
                    f"💰 师德点已退还 {goods_cost_ref}（当前 {player.virtue_points}）。清理储物戒后再试。"
                )
            return
        yield event.plain_result(msg)

    # ===== v6.16 排行扩展 =====
    @filter.command("功德榜", "查看功德与业力排行")
    @require_whitelist
    async def handle_karma_rank(self, event: MessageEvent):
        success, msg = await self.rank_mgr.get_karma_ranking()
        yield event.plain_result(await self._with_my_rank(msg, "karma", event))

    @filter.command("气运榜", "查看全服气运之子")
    @require_whitelist
    async def handle_luck_rank(self, event: MessageEvent):
        success, msg = await self.rank_mgr.get_luck_ranking()
        yield event.plain_result(await self._with_my_rank(msg, "luck", event))

    @filter.command("师德榜", "查看传道真人排行")
    @require_whitelist
    async def handle_virtue_rank(self, event: MessageEvent):
        success, msg = await self.rank_mgr.get_virtue_ranking()
        yield event.plain_result(await self._with_my_rank(msg, "virtue", event))

        # ===== v6.20 宗门协作 & 悬赏助力 =====
    @filter.command("仙谱", "查看你在全服修士中的位置")
    @require_whitelist
    async def handle_xianpu(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        all_players = await self.db.get_all_players()
        total = len(all_players)
        # 注册序
        reg_rank = "未知"
        pct_text = ""
        try:
            sorted_by_exp = sorted(all_players, key=lambda p: p.experience, reverse=True)
            my_idx = next((i for i, p in enumerate(sorted_by_exp, 1) if p.user_id == player.user_id), None)
            if my_idx:
                reg_rank = f"第 {my_idx} 位"
                pct = (1 - my_idx / max(1, total)) * 100
                pct_text = f"你的修为已超越全服 {pct:.0f}% 的修士"
        except Exception:
            pct_text = ""
        # 境界分布
        higher = sum(1 for p in all_players if p.level_index > player.level_index)
        lines = [
            "📖 仙谱",
            "━━━━━━━━━━━━━━━",
            f"全服在册修士：{total} 位",
            f"修为排名：{reg_rank}" + (f" / {total}" if reg_rank != "未知" else ""),
        ]
        if pct_text:
            lines.append(f"📊 {pct_text}")
        lines.append(f"⛰️ 境界高于你的修士：{higher} 位")
        lines.append(f"🧭 当前境界：{player.get_level(self.config_manager)}")
        lines.append("━━━━━━━━━━━━━━━")
        lines.append("💡 仙路漫漫，与其仰望他人，不如低头赶路")
        # v3.25.0 仙谱升级卡片
        async for r in self.send_text_card(event, "\n".join(lines), "info", "📖 仙谱", "全服修士名鉴"):
            yield r

    @filter.command("宗门丹会", "宗主开启丹会，全宗免费领丹（需炼丹房3级，每周一次）")
    @require_whitelist
    async def handle_sect_pill_party(self, event: MessageEvent):
        import random as _random
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not player.sect_id:
            yield event.plain_result("❌ 你还未加入宗门。")
            return
        sect = await self.db.ext.get_sect_by_id(player.sect_id)
        if not sect:
            yield event.plain_result("❌ 宗门信息异常。")
            return
        # 权限：宗主开启
        if sect.sect_owner != player.user_id:
            yield event.plain_result("❌ 只有宗主才能开启丹会。")
            return
        # 炼丹房等级
        try:
            import json as _json
            lv = _json.loads(getattr(sect, "buildings", "{}") or "{}").get("炼丹房", 0)
        except Exception:
            lv = 0
        if lv < 3:
            yield event.plain_result(f"❌ 丹会需要【炼丹房】达到 3 级（当前 {lv}）。先 /升级建筑 炼丹房")
            return
        # 每周一次
        week = __import__("time").strftime("%G-W%V")
        key = f"pill_party_{player.sect_id}_{week}"
        opened = await self.db.ext.get_system_config(key)
        if opened:
            yield event.plain_result("❌ 本周丹会已开启过，下周再来。")
            return
        await self.db.ext.set_system_config(key, "1")
        # 宗主自己先领（v3.25.5 修复：原代码只发文案未实际发放丹药；且旧奖池 5 个丹药名中
        # 4 个不存在于配置，唯一存在的也会被储物戒拒绝——丹药必须走丹药背包）
        pills_pool = ["炼气丹", "聚灵丹", "凝气丹", "培元丹", "凝神丹"]
        pill = _random.choice(pills_pool)
        await self.pill_handler.pill_manager.add_pill_to_inventory(player, pill, 2)
        yield event.plain_result(
            "🍶 宗门丹会开启！\n"
            f"【{sect.sect_name}】炼丹房灯火通明，香飘十里。\n"
            f"你先领取了【{pill}】x2（已放入丹药背包）。\n"
            f"💡 全宗成员 7 天内发送 /领丹会丹 即可各领一枚"
        )

    @filter.command("领丹会丹", "领取本宗丹会丹药（每周一次）")
    @require_whitelist
    async def handle_claim_pill_party(self, event: MessageEvent):
        import random as _random
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not player.sect_id:
            yield event.plain_result("❌ 你还未加入宗门。")
            return
        week = __import__("time").strftime("%G-W%V")
        opened = await self.db.ext.get_system_config(f"pill_party_{player.sect_id}_{week}")
        if not opened:
            yield event.plain_result("❌ 本宗本周尚未开启丹会（宗主每周可开启一次）。")
            return
        claim_key = f"pill_party_claim_{player.sect_id}_{week}_{player.user_id}"
        claimed = await self.db.ext.get_system_config(claim_key)
        if claimed:
            yield event.plain_result("❌ 本周已领过丹会丹了。")
            return
        # 随机丹药池（v3.25.5 修复：原池 5 个名字仅 1 个存在于配置；改用丹药背包发放，
        # 储物戒 store_item 会拒绝丹药）
        pills_pool = ["炼气丹", "聚灵丹", "凝气丹", "培元丹", "凝神丹"]
        pill = _random.choice(pills_pool)
        await self.pill_handler.pill_manager.add_pill_to_inventory(player, pill, 2)
        await self.db.ext.set_system_config(claim_key, "1")
        yield event.plain_result(
            f"🍶 丹会领丹成功！\n"
            f"获得【{pill}】x2（已放入丹药背包）\n"
            f"💡 服用后增益生效，/丹药背包 查看"
        )

    # ===== v3.26.0 镇妖塔 =====
    @filter.command("镇妖塔", "挑战镇妖塔下一层妖兽（每日3次，层数越高越强）")
    @require_whitelist
    async def handle_tower_challenge(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        old_best = await self.tower_mgr.get_best(player.user_id)
        _ok, msg, _new_record = await self.tower_mgr.challenge(player)
        yield event.plain_result(msg)
        # 称号：登塔层数（破阵先锋 10 层 / 镇妖塔主 20 层）
        if _ok:
            new_best = await self.tower_mgr.get_best(player.user_id)
            if new_best > old_best:
                try:
                    tmsg = await self.title_hooks.bump_value(player, "tower_floor", new_best)
                    if tmsg: yield event.plain_result(tmsg)
                except Exception:
                    pass

    @filter.command("镇妖塔扫荡", "扫荡已通关最高层（每日2次，60%收益）")
    @require_whitelist
    async def handle_tower_sweep(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.tower_mgr.sweep(player)
        yield event.plain_result(msg)

    @filter.command("镇妖塔榜", "查看全服登塔排行")
    @require_whitelist
    async def handle_tower_rank(self, event: MessageEvent):
        # v7.1：底部追加「我的排名」
        yield event.plain_result(
            await self.tower_mgr.get_ranking(user_id=str(event.get_sender_id())))

    # ===== v3.26.0 功德善堂 =====
    @filter.command("功德善堂", "查看功德货架（行善积德的回报）")
    @require_whitelist
    async def handle_merit_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.merit_mgr.get_panel(player))

    @filter.command("功德兑换", "功德善堂兑换 <编号>（消耗功德）")
    @require_whitelist
    async def handle_merit_redeem(self, event: MessageEvent, item_id: str = "0"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        try:
            idx = int(item_id)
        except ValueError:
            idx = 0
        _ok, msg = await self.merit_mgr.redeem(player, idx)
        yield event.plain_result(msg)

    # ===== v3.26.0 灵兽探险 =====
    @filter.command("灵兽派遣", "派灵兽外出探险8小时（可选地点）")
    @require_whitelist
    async def handle_pet_expedition(self, event: MessageEvent, dest: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.pet_mgr.start_expedition(player, (dest or "").strip())
        yield event.plain_result(msg)

    @filter.command("灵兽归来", "收取灵兽探险成果")
    @require_whitelist
    async def handle_pet_expedition_collect(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.pet_mgr.collect_expedition(player)
        yield event.plain_result(msg)

    # ===== v3.27.0 除妖 =====
    @filter.command("除妖", "猎杀一只与自身境界相当的野外妖兽（每日5次）")
    @require_whitelist
    async def handle_hunt(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _report, msg, win = await self.hunt_mgr.hunt(player)
        yield event.plain_result(msg)
        # 称号：降妖伏魔（累计50只）
        if win:
            try:
                total = await self.hunt_mgr.get_total(player.user_id)
                tmsg = await self.title_hooks.bump_value(player, "hunt_count", total)
                if tmsg: yield event.plain_result(tmsg)
            except Exception:
                pass

    @filter.command("除妖信息", "查看除妖体力与累计战绩")
    @require_whitelist
    async def handle_hunt_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.hunt_mgr.get_panel(player))

    # ===== v3.43.0 妖兽图鉴 =====
    @filter.command("妖兽图鉴", "查看妖兽收集进度（集齐8种奖励2万灵石）")
    @require_whitelist
    async def handle_bestiary(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        text = await self.hunt_mgr.get_bestiary(player)
        # ===== v3.52.6 图片卡片：网格图鉴，已收录亮格 / 未收录灰格 =====
        try:
            from .utils.image_generator import render_card_async, card_enabled
            if card_enabled("CARD_BESTIARY"):
                data = await self.hunt_mgr.bestiary_items(player)
                claim_msg = await self.hunt_mgr.maybe_claim_bestiary(player)
                sections = [
                    {"name": "妖兽图谱", "grid": data["items"], "grid_cols": 4},
                ]
                footer = claim_msg or f"/除妖 遭遇新物种即自动收录 · 集齐 {data['total']} 种奖励 {data['reward']:,} 灵石"
                card_path = await render_card_async(
                    "spirit", "妖兽图鉴",
                    f"收集进度 {data['collected']}/{data['total']}",
                    sections=sections,
                    footer=footer,
                )
                if card_path:
                    yield event.image_result(card_path)
                    return
        except Exception as e:
            logger.warning(f"妖兽图鉴卡片生成失败（已降级文本）: {e}")
        yield event.plain_result(text)

    # ===== v3.28.0 顿悟与道心 =====
    @filter.command("悟道", "查看道心与顿悟状态（出关可触发顿悟）")
    @require_whitelist
    async def handle_enlighten_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.enlighten_mgr.get_panel(player))

    # ===== v3.29.0 云游商人 =====
    @filter.command("云游商人", "查看限时特惠货品（每2小时刷新）")
    @require_whitelist
    async def handle_wander_merchant(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        yield event.plain_result(await self.wmerch_mgr.get_board(player))

    @filter.command("云游购买", "购买云游商人特惠 <编号>（每件限购1份）")
    @require_whitelist
    async def handle_wander_buy(self, event: MessageEvent, item_id: str = "0"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        try:
            idx = int(item_id)
        except ValueError:
            idx = 0
        _ok, msg = await self.wmerch_mgr.buy(player, idx)
        yield event.plain_result(msg)

    # ===== v3.30.0 段位天梯 =====
    @filter.command("天梯", "查看PVP段位天梯（决斗/切磋累积积分）")
    @require_whitelist
    async def handle_ladder_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.ladder_mgr.get_panel(player))

    @filter.command("天梯领取", "领取已达段位的里程碑奖励")
    @require_whitelist
    async def handle_ladder_claim(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.ladder_mgr.claim_milestone(player)
        yield event.plain_result(msg)

    @filter.command("天梯榜", "查看全服天梯高手")
    @require_whitelist
    async def handle_ladder_rank(self, event: MessageEvent):
        # v7.1：底部追加「我的排名」
        yield event.plain_result(
            await self.ladder_mgr.get_ranking(user_id=str(event.get_sender_id())))

    # ===== v3.31.0 轮回天赋 =====
    @filter.command("轮回天赋", "查看轮回天赋树（需至少转生1次）")
    @require_whitelist
    async def handle_talent_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.reinc_mgr.get_talents_panel(player))

    @filter.command("轮回悟道", "参悟轮回天赋 <节点名>（消耗仙缘点）")
    @require_whitelist
    async def handle_talent_upgrade(self, event: MessageEvent, node: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.reinc_mgr.upgrade_talent(player, node)
        yield event.plain_result(msg)

    # ===== v3.32.0 灵潮事件 =====
    @filter.command("灵潮", "查看全服灵潮状态（灵潮期间修炼收益+30%）")
    @require_whitelist
    async def handle_spirit_tide(self, event: MessageEvent):
        yield event.plain_result(await self.spirit_tide_mgr.get_status())

    # ===== v3.33.0 宗门秘境 =====
    @filter.command("宗门秘境", "查看本宗秘境与妖王状态")
    @require_whitelist
    async def handle_sect_raid_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not player.sect_id:
            yield event.plain_result("❌ 你还未加入宗门。")
            return
        sect = await self.db.ext.get_sect_by_id(player.sect_id)
        if not sect:
            yield event.plain_result("❌ 宗门信息异常。")
            return
        yield event.plain_result(await self.sect_raid_mgr.get_panel(player, sect))

    # ===== v3.34.0 仙途回忆录 =====
    @filter.command("回忆录", "查看你的仙途生涯年报（战斗/积累/生活全览）")
    @require_whitelist
    async def handle_memoir(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        text = await self.memoir_mgr.get_memoir(player)
        # ===== v3.52.6 图片卡片：生涯年报整行渲染 =====
        async for r in self.send_text_card(
            event, text, "info", "仙途回忆录",
            f"{player.user_name or '道友'} 的修行生涯",
            footer="战斗 / 积累 / 生活全览 · 数据随玩法实时累计",
            card_key="CARD_MEMOIR",
        ):
            yield r

    # ===== v3.35.0 妖兽巢穴入侵 =====
    @filter.command("开启巢穴入侵", "管理员开启全服妖兽巢穴防御战（30分钟）")
    @require_whitelist
    async def handle_nest_start(self, event: MessageEvent):
        if not self._check_boss_admin(event):
            yield event.plain_result("❌ 你没有权限！")
            return
        _ok, msg = await self.nest_mgr.start()
        yield event.plain_result(msg)

    @filter.command("驰援巢穴", "迎战浪潮妖兽，镇压伤害计入全服目标（每日3次）")
    @require_whitelist
    async def handle_nest_contribute(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.nest_mgr.contribute(player)
        yield event.plain_result(msg)

    @filter.command("巢穴状态", "查看妖兽巢穴入侵进度")
    @require_whitelist
    async def handle_nest_status(self, event: MessageEvent):
        yield event.plain_result(await self.nest_mgr.get_status())

    # ===== v3.36.0 天道盘 =====
    @filter.command("天道盘", "查看全服每日赌盘（押注瓜分奖池）")
    @require_whitelist
    async def handle_dao_board(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.dao_bet_mgr.get_board(player))

    @filter.command("天道盘押", "天道盘押注 <红|玄> <灵石>（当日24点开奖）")
    @require_whitelist
    async def handle_dao_bet(self, event: MessageEvent, side: str = "", amount: str = "0"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.dao_bet_mgr.bet(player, side, amount)
        yield event.plain_result(msg)

    # ===== v3.37.0 仙府传功 =====
    # ===== v3.41.0 心魔试炼（出师考）=====
    @filter.command("出师考", "弟子挑战心魔（每日1次，通过后出师奖励翻倍）")
    @require_whitelist
    async def handle_graduation_trial(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.social_mgr.graduation_trial(player)
        yield event.plain_result(msg)

    # ===== v3.44.0 师门威望 =====
    @filter.command("师门威望", "查看名师威望与里程碑（弟子出师+10）")
    @require_whitelist
    async def handle_prestige_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.social_mgr.get_prestige_panel(player))

    # ===== v3.48.0 宗门捐献周榜 =====
    @filter.command("宗门捐献榜", "查看本周宗门捐献排行")
    @require_whitelist
    async def handle_sect_donate_rank(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.sect_mgr.get_donate_ranking(player))

    # ===== v3.55.2 宗门贡献商店（SectShopManager 早已实现，但迁移后指令从未接线）=====
    @filter.command("贡献商店", "宗门贡献商店面板")
    @require_whitelist
    async def handle_sect_shop(self, event: MessageEvent):
        if not getattr(self.sect_shop_mgr, "enabled", True):
            yield event.plain_result("❌ 宗门贡献商店已被管理员关闭。")
            return
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not getattr(player, "sect_id", 0):
            yield event.plain_result("❌ 你还未加入宗门，无法使用贡献商店。")
            return
        sect = await self.db.ext.get_sect_by_id(player.sect_id)
        if not sect:
            yield event.plain_result("❌ 宗门信息异常！")
            return
        yield event.plain_result(await self.sect_shop_mgr.get_panel(player, sect))

    @filter.command("贡献兑换", "消耗宗门贡献兑换稀有物品")
    @require_whitelist
    async def handle_sect_shop_redeem(self, event: MessageEvent, idx: str = ""):
        if not getattr(self.sect_shop_mgr, "enabled", True):
            yield event.plain_result("❌ 宗门贡献商店已被管理员关闭。")
            return
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not getattr(player, "sect_id", 0):
            yield event.plain_result("❌ 你还未加入宗门，无法使用贡献商店。")
            return
        sect = await self.db.ext.get_sect_by_id(player.sect_id)
        if not sect:
            yield event.plain_result("❌ 宗门信息异常！")
            return
        if not str(idx).strip().isdigit():
            yield event.plain_result("用法：/贡献兑换 <编号>（编号见 /贡献商店）")
            return
        _ok, msg = await self.sect_shop_mgr.redeem(player, sect, int(idx))
        yield event.plain_result(msg)

    @filter.command("师门威望领取", "领取已达威望里程碑奖励")
    @require_whitelist
    async def handle_prestige_claim(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.social_mgr.claim_prestige_milestone(player)
        yield event.plain_result(msg)

    @filter.command("传功", "传功 @后辈（境界≥15带≤8，后辈得修为你得功德）")
    @require_whitelist
    async def handle_mentor_transfer(self, event: MessageEvent, target: str = ""):
        mentor = await self.db.get_player_by_id(event.get_sender_id())
        if not mentor:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        target_id = await self._extract_at_target(event, target)
        if not target_id:
            yield event.plain_result("❌ 请 @对方 指定受功的后辈。用法：/传功 @道友")
            return
        if target_id == mentor.user_id:
            yield event.plain_result("❌ 不能给自己传功。")
            return
        junior = await self.db.get_player_by_id(target_id)
        if not junior:
            yield event.plain_result("❌ 对方还未踏入修仙之路。")
            return
        _ok, msg = await self.mentor_mgr.transfer(self.db, mentor, junior)
        yield event.plain_result(msg)

    # ===== v3.50.0 天道封号台 + 仙缘突破卷 =====
    @filter.command("封号台", "查看本月可竞拍封号")
    @require_whitelist
    async def handle_title_auction_board(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.title_auction_mgr.get_board(player))

    @filter.command("竞拍封号", "竞拍封号 <编号>（灵石扣款即得，每号限1人/月）")
    @require_whitelist
    async def handle_title_auction_bid(self, event: MessageEvent, idx: str = "0"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        try:
            idx_int = int(idx)
        except ValueError:
            idx_int = 0
        _ok, msg = await self.title_auction_mgr.bid(player, idx_int)
        yield event.plain_result(msg)

    # ===== v3.52.0 灵根品阶 =====
    @filter.command("洗髓灵根", "查看/提升灵根品阶（影响修炼速度倍率）")
    @require_whitelist
    async def handle_root_grade(self, event: MessageEvent, action: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if action.strip() in ("升级", "洗髓", "提升"):
            _ok, msg = await self.root_grade_mgr.upgrade(player)
        else:
            msg = await self.root_grade_mgr.get_panel(player)
        yield event.plain_result(msg)

    @filter.command("仙缘突破卷", "仙缘点兑突破成功率卷（150点/张,+8%）")
    @require_whitelist
    async def handle_bt_charge(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.reinc_mgr.buy_bt_charge(player)
        yield event.plain_result(msg)

    # ===== v3.45.0 秘境藏宝图 =====
    @filter.command("藏宝图", "查看藏宝图碎片与完整图数量")
    @require_whitelist
    async def handle_tmap_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.tmap_mgr.get_panel(player))

    @filter.command("合成藏宝图", "5张碎片合成1张完整藏宝图")
    @require_whitelist
    async def handle_tmap_synth(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.tmap_mgr.synth(player)
        yield event.plain_result(msg)

    @filter.command("探寻宝藏", "消耗1张藏宝图掘开上古秘藏")
    @require_whitelist
    async def handle_tmap_explore(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.tmap_mgr.explore(player)
        yield event.plain_result(msg)

    # ===== v3.39.0 丹药合成 =====
    @filter.command("丹药合成", "查看丹药合成配方（三丹归一）")
    @require_whitelist
    async def handle_pill_synth_panel(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.pill_synth_mgr.get_panel(player))

    # ===== v3.46.0 仙侣送礼 =====
    @filter.command("仙侣送礼", "仙侣送礼 <物品名> (结契道侣互赠,羁绊+2)")
    @require_whitelist
    async def handle_marriage_gift(self, event: MessageEvent, item_name: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.marriage_mgr.send_gift(player, item_name, self.storage_ring_mgr)
        yield event.plain_result(msg)

    # ===== v3.42.0 灵石红包 =====
    @filter.command("发红包", "发拼手气红包 <总额> <份数>（5分钟有效）")
    @require_whitelist
    async def handle_redpacket_send(self, event: MessageEvent, total: str = "0", count: str = "1"):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.redpacket_mgr.send(player, total, count)
        yield event.plain_result(msg)

    @filter.command("抢红包", "抢红包 <编号>（手气最佳有彩蛋）")
    @require_whitelist
    async def handle_redpacket_grab(self, event: MessageEvent, packet_id: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.redpacket_mgr.grab(player, packet_id)
        yield event.plain_result(msg)

    @filter.command("红包详情", "查看红包领取记录 <编号>")
    @require_whitelist
    async def handle_redpacket_info(self, event: MessageEvent, packet_id: str = ""):
        yield event.plain_result(await self.redpacket_mgr.get_info(packet_id))

    @filter.command("合成丹药", "合成丹药 <产物名>（3颗原料+1000炉费）")
    @require_whitelist
    async def handle_pill_synth(self, event: MessageEvent, product: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        _ok, msg = await self.pill_synth_mgr.synth(player, product)
        yield event.plain_result(msg)

    @filter.command("召唤宗门Boss", "宗主/长老消耗2000资材召唤秘境妖王")
    @require_whitelist
    async def handle_sect_raid_summon(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not player.sect_id:
            yield event.plain_result("❌ 你还未加入宗门。")
            return
        sect = await self.db.ext.get_sect_by_id(player.sect_id)
        if not sect:
            yield event.plain_result("❌ 宗门信息异常。")
            return
        if player.sect_position not in (0, 1):
            yield event.plain_result("❌ 只有宗主或长老才能召唤秘境妖王。")
            return
        _ok, msg = await self.sect_raid_mgr.summon(player, sect)
        yield event.plain_result(msg)

    @filter.command("讨伐宗门Boss", "讨伐本宗秘境妖王（每日2次，斩杀全宗发奖）")
    @require_whitelist
    async def handle_sect_raid_challenge(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not player.sect_id:
            yield event.plain_result("❌ 你还未加入宗门。")
            return
        _ok, msg, _killed = await self.sect_raid_mgr.challenge(player, player.sect_id)
        yield event.plain_result(msg)

    @filter.command("宗门协作榜", "查看宗门协作周榜与本宗贡献")
    @require_whitelist
    async def handle_sect_coop_board(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.sect_coop.weekly_board(player))

    @filter.command("悬赏助力", "助力他人悬赏，获得奖励分成")
    @require_whitelist
    async def handle_bounty_assist(self, event: MessageEvent, target: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        target_id = await self._extract_at_target(event, target)
        if not target_id:
            yield event.plain_result(
                "🤝【悬赏助力】\n"
                "━━━━━━━━━━━━━━━\n"
                "用法：/悬赏助力 @正在做悬赏的道友\n"
                "收益：获得对方悬赏奖励的 10% + 功德1\n"
                "限制：每个悬赏最多 3 人助力，每人限 1 次"
            )
            return
        success, msg = await self.bounty_assist.assist(player, target_id)
        yield event.plain_result(msg)

    # ===== v6.21 装备图鉴（套装鉴识）=====
    @filter.command("信箱", "查看离线期间的事件信件")
    @require_whitelist
    async def handle_mailbox(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        yield event.plain_result(await self.mailbox.view(player))

    @filter.command("装备图鉴", "鉴识当前装备的套装效果与全部已知套装")
    @require_whitelist
    async def handle_equip_set(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        text = self.equip_sets.panel(player)
        # ===== v3.52.6 图片卡片：已触发套装 + 已知套装分区 =====
        try:
            from .utils.image_generator import render_card_async, card_enabled
            if card_enabled("CARD_EQUIPSET"):
                items = self.equip_sets.panel_items(player)
                sections = [
                    {"name": "已触发套装",
                     "rows": items["triggered"] or [("—", "未触发任何套装，可凑齐同前缀装备")]},
                    {"name": "已知套装", "rows": items["known"]},
                ]
                card_path = await render_card_async(
                    "combat", "套装鉴识", f"{player.user_name or '道友'} 的装备套装",
                    sections=sections,
                    footer="同名前缀的武器/防具/心法同时穿戴即可触发",
                )
                if card_path:
                    yield event.image_result(card_path)
                    return
        except Exception as e:
            logger.warning(f"装备图鉴卡片生成失败（已降级文本）: {e}")
        yield event.plain_result(text)

    # ===== v6.17 称号系统 =====
    # ===== v6.20 新手七日仙途 =====
    @filter.command("新手七日", "查看七日任务进度并一键领取奖励")
    @require_whitelist
    async def handle_first_week(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        # 记录创建行为（第1天）
        try:
            await self.first_week.record_action(player, "created")
        except Exception:
            pass
        # 先尝试一键领取
        try:
            ok, cmsg = await self.first_week.claim(player)
            if ok:
                yield event.plain_result(cmsg)
        except Exception:
            pass
        yield event.plain_result(await self.first_week.onboarding_panel(player))

    @filter.command("称号图鉴", "查看全部称号与收集进度")
    @require_whitelist
    async def handle_title_collection(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return

        sync_msg = ""
        try:
            # 1. 触发历史称号校验补齐
            sync_msg = await self.title_mgr.sync_missing_titles(player) or ""
        except Exception as e:
            logger.exception(f"称号图鉴补齐失败 uid={player.user_id}: {e}")

        text = ""
        try:
            # 2. 渲染图鉴
            text = self.title_mgr.collection_view(player)
            if sync_msg:
                text += sync_msg
        except Exception as e:
            logger.exception(f"称号图鉴渲染失败 uid={player.user_id}: {e}")
            text = "❌ 称号图鉴读取失败，请稍后再试。"

        # ===== v3.52.6 图片卡片：按品阶网格渲染，锁定称号灰显问号 =====
        try:
            from .utils.image_generator import render_card_async, card_enabled
            if card_enabled("CARD_TITLE_CODEX"):
                data = self.title_mgr.collection_items(player)
                sections = [
                    {"name": f"{tier_name}（{sum(1 for c in cells if c['on'])}/{len(cells)}）",
                     "grid": cells, "grid_cols": 4}
                    for tier_name, cells in data["tiers"]
                ]
                card_path = await render_card_async(
                    "craft", "称号图鉴",
                    f"已收集 {data['owned']}/{data['total']} · ★ 为生效中",
                    sections=sections,
                    footer="/佩戴称号 <名> 更换展示 · 加成按最高品阶自动生效",
                )
                if card_path:
                    yield event.image_result(card_path)
                    return
        except Exception as e:
            logger.warning(f"称号图鉴卡片生成失败（已降级文本）: {e}")

        # 修复了原代码这里重复调用 collection_view 导致兜底失效的 Bug
        yield event.plain_result(text)

    @filter.command("佩戴称号", "更换展示的称号（加成自动按最高品阶生效）")
    @require_whitelist
    async def handle_title_equip(self, event: MessageEvent, name: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
            
        # equip_display 内部已经做了去空格、去@符号、自动推荐最高品阶等容错处理
        success, msg = self.title_mgr.equip_display(player, name)
        if success:
            await self.db.update_player(player)
        yield event.plain_result(msg)

    @filter.command("我的称号", "查看当前拥有的所有称号")
    @require_whitelist
    async def handle_my_title(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
            
        try:
            # 1. 触发历史称号校验补齐
            sync_msg = await self.title_mgr.sync_missing_titles(player)
            
            # 2. 渲染拥有的全量称号面板
            res = self.title_mgr.my_titles_summary(player)
            
            # 3. 如果有补发，附加提示
            if sync_msg:
                res += sync_msg
        except Exception as e:
            logger.exception(f"我的称号渲染失败 uid={player.user_id}: {e}")
            res = "❌ 称号数据读取失败，请稍后再试。"
            
        yield event.plain_result(res)

    @staticmethod
    def _res_text(r) -> str:
        """把 handler 的产出统一解成纯文本。

        历史坑（两次）：
          - AstrBot 版：handler 产出 MessageEventResult，直接 str() 得到
            'MessageEventResult(chain=[...])' 垃圾 —— v3.25.4 用 .chain 解包修过一次；
          - ElainaBot 版：结果对象换成了 compat.api.event 的 _TextResult / _ImageResult，
            它们既不是 str 也没有 .chain，于是最后那句 `return str(r)` 又把
            '<plugins..._ImageResult object at 0x7f...>' 当文本返回，
            排行榜/宗门列表/银行/悬赏令/任务榜等 12 条指令的卡片正文全成了这种垃圾。
        现在按 kind 精确取值，并且**绝不**回落到 repr。
        """
        if r is None:
            return ""
        if isinstance(r, str):
            return r
        # AstrBot 风格结果对象（兼容保留）
        chain = getattr(r, "chain", None)
        if chain:
            parts = []
            for comp in chain:
                if getattr(comp, "type", "") == "Plain":
                    parts.append(getattr(comp, "text", "") or "")
            return "\n".join(p for p in parts if p)
        # ElainaBot compat 结果对象
        kind = getattr(r, "kind", None)
        if kind == "text":
            return getattr(r, "text", "") or ""
        if kind == "image":
            return ""  # 图片结果没有可聚合的文本，由 _collect_card 透传
        text = getattr(r, "text", None)
        return text if isinstance(text, str) else ""

    async def _with_my_rank(self, text: str, kind: str, event, sect_id: int = None) -> str:
        """v7.1：在排行榜文本最底部追加「我的排名」一行（查询异常不影响榜单）。"""
        from .managers.self_rank import append_my_rank
        if not text:
            return text
        try:
            uid = str(event.get_sender_id())
            player = await self.db.get_player_by_id(uid)
            line = await self.rank_mgr.my_rank_line(kind, uid, sect_id=sect_id, player=player)
        except Exception as e:
            _logger.warning(f"【修仙插件】『我的排名』计算失败（不影响榜单）: {e}")
            return text
        return append_my_rank(text, line)

    async def _collect_card(self, event, inner, bg: str, title: str, subtitle: str = "",
                            footer: str = "", card_key: str = None):
        """把内部 handler 的结果聚合成一张卡片发出。

        关键修复：内部 handler 若自己已经产出图片（如 v3.25.0 起排行榜内部就渲染好卡片），
        直接透传该图片，不再二次包壳——否则外层会拿到图片结果对象并把它当文本塞进新卡片，
        用户看到的就是 '<...object at 0x...>'。纯文本则聚合渲染成卡片，渲染失败回退纯文本。
        """
        texts, images = [], []
        async for r in inner:
            if getattr(r, "kind", None) == "image":
                images.append(r)
                continue
            text = self._res_text(r)
            if text:
                texts.append(text)
        if images:
            for r in images:
                yield r
            return
        if not texts:
            return
        merged = "\n".join(texts).strip()
        # 只有一句报错/提示（如「❌ 暂无宗门数据！」）时不值得占用一张卡片，直接发文本
        if "\n" not in merged and (len(merged) <= 60 or merged[0] in "❌⚠️💔"):
            yield event.plain_result(merged)
            return
        async for r in self.send_text_card(event, merged, bg, title, subtitle, footer, card_key):
            yield r

    async def send_text_card(self, event: MessageEvent, text: str, bg: str,
                             title: str, subtitle: str = "", footer: str = "",
                             card_key: str = None):
        """把多行文本渲染成卡片发送；渲染失败/关闭时回退原文。
        自动剔除 ━ 分隔线与首行同义标题（v3.25.1 改为精确同义，保留"第X届"等附加信息）。
        v3.25.1：上限提到 40 行，超出时在卡片尾部明确提示截断。
        v3.52.6：card_key 提供后受 IMAGE_CARDS 对应开关控制（None 保持旧行为总是渲染）。"""
        try:
            # 卡片正文同样支持自定义（key 用「指令·卡片」与文本回复分开）
            if text:
                _card_cmd = f"{_CURRENT_CMD.get()}·卡片" if _CURRENT_CMD.get() else ""
                _orig_card_text = text
                if _card_cmd:
                    text = _reply_customizer.apply(_card_cmd, _orig_card_text)
                    try:
                        await _reply_customizer.record(_card_cmd, _orig_card_text)
                    except Exception:
                        pass
            if card_key:
                from .utils.image_generator import card_enabled
                if not card_enabled(card_key):
                    yield event.plain_result(text)
                    return
            # v3.25.3 修复：`..utils` 相对导入越界（v3.24 搬回遗留），卡片生成静默失败
            from .utils.image_generator import render_card_async
            lines = [ln.rstrip() for ln in (text or "").splitlines()]
            lines = [ln for ln in lines if ln.strip() and set(ln.strip()) != {"━"}]
            # 首行与卡片标题"完全同义"才去掉（核心字符相等），避免误删"第X届"等有效信息
            import re as _re
            def _core(s: str) -> str:
                return _re.sub(r'[^\w\u4e00-\u9fff]', '', s or '')
            if lines:
                head = _core(lines[0])
                title_core = _core(title)
                if head and title_core and (head == title_core or head in title_core):
                    lines = lines[1:]
            truncated = len(lines) > 40
            body = lines[:40]
            if truncated:
                body.append(f"⚠️ 内容较长，仅显示前 40 行（共 {len(lines)} 行）")
            path = await render_card_async(
                bg, title, subtitle,
                sections=[{"name": "详情", "rows": [], "lines": body}],
                footer=footer,
            )
            if path:
                yield event.image_result(path)
                return
        except Exception as e:
            # v3.25.3：卡片生成失败必须留痕（此前静默回退文本，线上无从排查）
            from .compat.api import logger
            logger.error(f"【修仙插件】卡片生成失败（已回退文本）: {e}")
        yield event.plain_result(text)

    async def _board_card(self, event, text: str, bg: str, title: str, subtitle: str = "", footer: str = "", card_key: str = None):
        """面板类文本 → 卡片（CardMixin.send_text_card 的薄封装）"""
        async for r in self.send_text_card(event, text, bg, title, subtitle, footer, card_key):
            yield r

    # ===== v3.19.0 新玩法指令 =====

    @filter.command("修仙天气", "查看今日天象与加成")
    @require_whitelist
    async def handle_weather_cmd(self, event: MessageEvent):
        async for r in self.weather_mgr.handle_weather(event):
            yield r

    @filter.command("仙界黄历", "查看今日黄历：宜事收益乘1.1忌事打九折，全服同览")
    @require_whitelist
    async def handle_almanac_cmd(self, event: MessageEvent):
        async for r in self.misc_handler.handle_almanac(event):
            yield r

    @filter.command("心魔挑战", "以自身面板生成心魔复制体：每日1次，胜得修为称号，败损修行")
    @require_whitelist
    async def handle_xinmo_cmd(self, event: MessageEvent):
        async for r in self.combat_handlers.handle_xinmo(event):
            yield r

    @filter.command("心魔榜", "查看全服降魔排行")
    @require_whitelist
    async def handle_xinmo_board_cmd(self, event: MessageEvent):
        async for r in self.combat_handlers.handle_xinmo_board(event):
            yield r

    @filter.command("收集图鉴", "查看称号图鉴收集进度与奖励")
    @require_whitelist
    async def handle_collection_cmd(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        grant_msg = await self.collection_mgr.check_and_grant(player)
        # ===== v3.52.6 图片卡片：档位行渲染，失败降级原文本流程 =====
        card_yielded = False
        try:
            from .utils.image_generator import render_card_async, card_enabled
            if card_enabled("CARD_COLLECTION"):
                data = await self.collection_mgr.milestone_items(player)
                rows = [(f"{status} · {label}", detail) for status, label, detail in data["rows"]]
                next_line = (f"还差 {data['next_gap']} 个称号达成下一档"
                             if data["next_gap"] else "全部档位奖励已领取")
                card_path = await render_card_async(
                    "craft", "图鉴收集计划",
                    f"当前称号 {data['owned']} 个 · 下一档 {next_line}",
                    sections=[{"name": "收集档位", "rows": rows}],
                    footer=(f"图鉴加成：永久修为 +{int(data['total_exp'] * 100)}% · 称号经突破/历练/决斗获得"
                            if data["total_exp"] else
                            "称号经突破/历练/决斗获得 · /称号图鉴 查看"),
                )
                if card_path:
                    yield event.image_result(card_path)
                    card_yielded = True
        except Exception as e:
            logger.warning(f"收集图鉴卡片生成失败（已降级文本）: {e}")
        if not card_yielded:
            async for r in self.collection_mgr.handle_collection(player, event):
                yield r
        if grant_msg:
            yield event.plain_result(grant_msg)

    @filter.command("签到里程碑", "查看本月签到进度与奖励")
    @require_whitelist
    async def handle_ckms_cmd(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        async for r in self.ckms_mgr.handle_milestone(player, event):
            yield r

    @filter.command("天骄榜", "查看天骄榜赛季排行")
    @require_whitelist
    async def handle_season_board(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        # v3.23.0：榜单只读——赛季推进/结算统一由定时循环触发，防并发双结算
        async for r in self._collect_card(event, self.season_mgr.handle_board(player, event),
                                          "rank", "🏆 天骄榜", "90 天赛季 · 修为增量排行",
                                          footer="榜一：50000 灵石 + 限定称号"):
            yield r

    @filter.command("观礼", "查看渡劫观礼奖池")
    @require_whitelist
    async def handle_trib_pool(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        async for r in self.tribbet_mgr.handle_pool(player, event):
            yield r

    @filter.command("观礼下注", "渡劫观礼下注：/观礼下注 <金额> [败]")
    @require_whitelist
    async def handle_trib_bet(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        parts = (arg or "").split()
        if not parts or not parts[0].isdigit():
            yield event.plain_result("用法：/观礼下注 <金额> [败]\n💡 末尾加'败'即押渡劫失败，不加则押成功。金额 100-100000。")
            return
        side = "fail" if len(parts) > 1 and "败" in parts[1] else "success"
        ok, msg = await self.tribbet_mgr.place_bet(player, int(parts[0]), side)
        yield event.plain_result(msg)

    @filter.command("轮回宝阁", "周目专属商店（轮回玉兑换）")
    @require_whitelist
    async def handle_samsara_shop(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        async for r in self.samsara_mgr.handle_shop(player, event):
            yield r

    @filter.command("轮回兑换", "轮回宝阁兑换：/轮回兑换 <编号>")
    @require_whitelist
    async def handle_samsara_buy(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        async for r in self.samsara_mgr.handle_buy(player, event, arg):
            yield r

    @filter.command("轮回信息", "查看轮回周目信息")
    @require_whitelist
    async def handle_samsara_info(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        async for r in self.samsara_mgr.handle_info(player, event):
            yield r

    @filter.command("灵植园", "群聊灵植园：/灵植园 或 /灵植园 种下 <作物名>")
    @require_whitelist
    async def handle_garden_cmd(self, event: MessageEvent, arg: str = ""):
        group_id = str(event.get_group_id() or "")
        if not group_id:
            yield event.plain_result("❌ 灵植园仅在群聊中开放。")
            return
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if arg.strip().startswith("种下"):
            crop_name = arg.strip()[2:].strip()
            ok, msg = await self.garden_mgr.plant(group_id, player, crop_name)
            yield event.plain_result(msg)
            return
        msg = await self.garden_mgr.handle_garden(group_id, event)
        yield event.plain_result(msg)

    @filter.command("照料灵园", "照料群聊灵植园（每人每日2次）")
    @require_whitelist
    async def handle_garden_tend(self, event: MessageEvent):
        group_id = str(event.get_group_id() or "")
        if not group_id:
            yield event.plain_result("❌ 灵植园仅在群聊中开放。")
            return
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        ok, msg = await self.garden_mgr.tend(group_id, player)
        yield event.plain_result(msg)

    @filter.command("收取灵园", "收取成熟的灵植园产出")
    @require_whitelist
    async def handle_garden_harvest(self, event: MessageEvent):
        group_id = str(event.get_group_id() or "")
        if not group_id:
            yield event.plain_result("❌ 灵植园仅在群聊中开放。")
            return
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        ok, msg = await self.garden_mgr.harvest(group_id, player)
        yield event.plain_result(msg)

    @filter.command("道侣试炼", "与道侣的每周共同任务")
    @require_whitelist
    async def handle_couple_quest(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        msg = await self.couple_quest_mgr.handle_quest(player, event)
        yield event.plain_result(msg)

    @filter.command("灵脉战", "查看仙盟灵脉据点战况")
    @require_whitelist
    async def handle_stronghold_board(self, event: MessageEvent):
        msg = await self.stronghold_mgr.handle_board(event)
        async for r in self._board_card(event, msg, "war", "⚔️ 灵脉据点战", "仙盟争霸 · 本周战况",
                                        footer="进攻灵脉 <编号> <灵石> · 1灵石=1分"):
            yield r

    @filter.command("进攻灵脉", "为宗门进攻灵脉据点：/进攻灵脉 <编号1-5> <灵石>")
    @require_whitelist
    async def handle_stronghold_attack(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        parts = (arg or "").split()
        if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
            yield event.plain_result("用法：/进攻灵脉 <编号1-5> <灵石>")
            return
        ok, msg = await self.stronghold_mgr.attack(player, int(parts[0]), int(parts[1]))
        yield event.plain_result(msg)

    @filter.command("扫荡秘境", "战力碾压的秘境可跳过探索直领收益：/扫荡秘境 <编号>")
    @require_whitelist
    async def handle_rift_sweep(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not (arg or "").strip().isdigit():
            yield event.plain_result("用法：/扫荡秘境 <秘境编号>（需境界超出该秘境需求 10 级以上）")
            return
        ok, msg = await self.rift_enhance_mgr.sweep(player, int(arg.strip()))
        yield event.plain_result(msg)

    @filter.command("秘境词缀", "查看今日全服秘境词缀")
    @require_whitelist
    async def handle_rift_affix(self, event: MessageEvent):
        async for r in self.rift_enhance_mgr.handle_affix(event):
            yield r

    @filter.command("悬赏行会", "查看玩家悬赏池")
    @require_whitelist
    async def handle_pblty_board(self, event: MessageEvent):
        async for r in self._collect_card(event, self.pblty_mgr.handle_board(event),
                                          "market", "📜 悬赏行会", "玩家悬赏 · 赏金托管",
                                          footer="发布悬赏 <描述> <赏金> · 接玩家悬赏 <编号>"):
            yield r

    @filter.command("发布悬赏", "发布玩家悬赏：/发布悬赏 <描述> <赏金>")
    @require_whitelist
    async def handle_pblty_post(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        parts = (arg or "").rsplit(maxsplit=1)
        if len(parts) < 2 or not parts[1].isdigit():
            yield event.plain_result("用法：/发布悬赏 <描述> <赏金>（描述 2-30 字，赏金 1000-500000，预扣托管）")
            return
        ok, msg = await self.pblty_mgr.post(player, parts[0].strip(), int(parts[1]))
        yield event.plain_result(msg)

    @filter.command("接玩家悬赏", "接取玩家悬赏：/接玩家悬赏 <编号>")
    @require_whitelist
    async def handle_pblty_take(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not (arg or "").strip().isdigit():
            yield event.plain_result("用法：/接玩家悬赏 <编号>（/悬赏行会 查看）")
            return
        ok, msg = await self.pblty_mgr.take(player, int(arg.strip()))
        yield event.plain_result(msg)

    @filter.command("玩家悬赏完成", "提交玩家悬赏领取赏金：/玩家悬赏完成 <编号>")
    @require_whitelist
    async def handle_pblty_done(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not (arg or "").strip().isdigit():
            yield event.plain_result("用法：/玩家悬赏完成 <编号>")
            return
        ok, msg = await self.pblty_mgr.verify_and_pay(player, int(arg.strip()))
        yield event.plain_result(msg)

    @filter.command("玩家悬赏取消", "取消自己发布的玩家悬赏：/玩家悬赏取消 <编号>")
    @require_whitelist
    async def handle_pblty_cancel(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not (arg or "").strip().isdigit():
            yield event.plain_result("用法：/玩家悬赏取消 <编号>")
            return
        ok, msg = await self.pblty_mgr.cancel(player, int(arg.strip()))
        yield event.plain_result(msg)

    # ===== v3.20.0 第二批新玩法指令 =====

    @filter.command("科举", "修仙科举答题：每日3次，答对得修为")
    @require_whitelist
    async def handle_quiz(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        async for r in self.quiz_mgr.handle_quiz(player, event):
            yield r

    @filter.command("答题", "科举作答：/答题 <题号> <A/B/C/D>")
    @require_whitelist
    async def handle_quiz_answer(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        parts = (arg or "").split()
        if len(parts) < 2 or not parts[0].isdigit():
            yield event.plain_result("用法：/答题 <题号> <A/B/C/D>")
            return
        ok, msg = await self.quiz_mgr.answer(player, int(parts[0]), parts[1].upper()[:1])
        yield event.plain_result(msg)

    @filter.command("罗盘", "幸运罗盘：每日免费1抽，/罗盘 抽 <N> 付费连抽")
    @require_whitelist
    async def handle_wheel(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        async for r in self.wheel_mgr.handle_wheel(player, event, (arg or "").strip()):
            yield r

    @filter.command("结契", "与另一位道友结为道侣：/结契 @道友")
    @require_whitelist
    async def handle_marriage_propose(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        target_id = await self._extract_at_target(event)
        if not target_id:
            yield event.plain_result("用法：/结契 @道友（对方发送 /接受结契 确认，5 分钟内有效）")
            return
        if target_id == player.user_id:
            yield event.plain_result("❌ 不能与自己结契。")
            return
        target = await self.db.get_player_by_id(target_id)
        if not target:
            yield event.plain_result("❌ 对方尚未开始修仙，无法结契。")
            return
        ok, msg = await self.marriage_mgr.propose(player, target)
        yield event.plain_result(msg)

    @filter.command("接受结契", "接受道友的结契提议")
    @require_whitelist
    async def handle_marriage_accept(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        ok, msg = await self.marriage_mgr.accept(player)
        yield event.plain_result(msg)

    @filter.command("解除结契", "解除道侣契约（需 1 万灵石分手费）")
    @require_whitelist
    async def handle_marriage_divorce(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        ok, msg = await self.marriage_mgr.divorce(player)
        yield event.plain_result(msg)

    @filter.command("结契信息", "查看道侣结契信息与羁绊加成")
    @require_whitelist
    async def handle_marriage_info(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        msg = await self.marriage_mgr.handle_info(player, event)
        yield event.plain_result(msg)

    @filter.command("成就", "查看修仙成就与完成状态")
    @require_whitelist
    async def handle_achievement(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        msg = await self.achievement_mgr.handle_list(player, event)
        async for r in self._board_card(event, msg, "ach", "🏅 修仙成就", "里程碑 · 一期一会",
                                        footer="成就领取 <编号> · 不可重复领取",
                                        card_key="CARD_ACHIEVE"):
            yield r

    @filter.command("成就领取", "领取已达成的成就奖励：/成就领取 <编号>")
    @require_whitelist
    async def handle_achievement_claim(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not (arg or "").strip():
            yield event.plain_result("用法：/成就领取 <编号>（/成就 查看列表）")
            return
        ok, msg = await self.achievement_mgr.claim(player, arg.strip())
        yield event.plain_result(msg)

    @filter.command("灵兽出战", "让契约灵兽协修（修炼/历练加成）")
    @require_whitelist
    async def handle_pet_battle(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        ok, msg = await self.petbattle_mgr.set_battle_pet(player)
        yield event.plain_result(msg)

    @filter.command("灵兽休战", "收回出战灵兽")
    @require_whitelist
    async def handle_pet_unbattle(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        ok, msg = await self.petbattle_mgr.unset(player)
        yield event.plain_result(msg)

    @filter.command("出战信息", "查看出战灵兽与协修加成")
    @require_whitelist
    async def handle_pet_battle_info(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        async for r in self.petbattle_mgr.handle_info(player, event):
            yield r

    @filter.command("夺宝", "抢夺现世的天材地宝（先到先得）")
    @require_whitelist
    async def handle_treasure_grab(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        ok, msg = await self.treasure_mgr.grab(player)
        yield event.plain_result(msg)

    @filter.command("天材地宝", "查看天材地宝现世状态")
    @require_whitelist
    async def handle_treasure_status(self, event: MessageEvent):
        async for r in self.treasure_mgr.handle_status(event):
            yield r

    # ===== v3.21.0 第三批新玩法指令 =====

    @filter.command("宗门科技", "查看宗门科技等级")
    @require_whitelist
    async def handle_sect_tech_board(self, event: MessageEvent):
        msg = await self.sect_tech_mgr.handle_board(event)
        async for r in self._board_card(event, msg, "sect", "🏛️ 宗门科技", "全宗被动加成",
                                        footer="宗门研科技 <名称> <灵石>"):
            yield r

    @filter.command("宗门研科技", "宗主/副宗主捐资升级宗门科技：/宗门研科技 <名称> <灵石>")
    @require_whitelist
    async def handle_sect_tech_research(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        parts = (arg or "").rsplit(maxsplit=1)
        if len(parts) < 2 or not parts[1].isdigit():
            yield event.plain_result("用法：/宗门研科技 <科技名称> <灵石>（/宗门科技 查看费用）")
            return
        ok, msg = await self.sect_tech_mgr.research(player, parts[0].strip(), int(parts[1]))
        yield event.plain_result(msg)

    @filter.command("斗法台", "斗法台锦标赛：/斗法台 查看，/斗法台 报名")
    @require_whitelist
    async def handle_tournament(self, event: MessageEvent, arg: str = ""):
        if (arg or "").strip() == "报名":
            player = await self.db.get_player_by_id(event.get_sender_id())
            if not player:
                yield event.plain_result("❌ 道友尚未踏入仙途。")
                return
            ok, msg = await self.tournament_mgr.signup(player)
            yield event.plain_result(msg)
            return
        msg = await self.tournament_mgr.handle_board(event)
        async for r in self._board_card(event, msg, "pvp", "⚔️ 斗法台锦标赛", "天道压制 · 单败淘汰",
                                        footer="斗法台 报名 · 周五自动开赛"):
            yield r

    @filter.command("拍卖行", "查看世界Boss战利品拍卖")
    @require_whitelist
    async def handle_loot_auction_board(self, event: MessageEvent):
        msg = await self.loot_auction_mgr.handle_board(event)
        async for r in self._board_card(event, msg, "market", "🔨 天机阁拍卖行", "世界Boss战利品竞拍",
                                        footer="竞拍 <金额> · 出价即托管"):
            yield r

    @filter.command("竞拍", "竞拍战利品：/竞拍 <金额>（全额托管，价高者得）")
    @require_whitelist
    async def handle_loot_auction_bid(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not (arg or "").strip().isdigit():
            yield event.plain_result("用法：/竞拍 <金额>（1000-1000000，加价至少 1000）")
            return
        ok, msg = await self.loot_auction_mgr.bid(player, int(arg.strip()))
        yield event.plain_result(msg)

    # ===== v3.22.0 第四批新玩法指令 =====

    @filter.command("登仙台", "查看全服世界工程进度")
    @require_whitelist
    async def handle_ascension_board(self, event: MessageEvent):
        msg = await self.ascension_mgr.handle_board(event)
        async for r in self._board_card(event, msg, "world", "⛩️ 登仙台", "全服世界工程",
                                        footer="助登仙台 <灵石> · 进阶全服有奖"):
            yield r

    @filter.command("助登仙台", "为登仙台捐献灵石：/助登仙台 <金额>")
    @require_whitelist
    async def handle_ascension_donate(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        if not (arg or "").strip().isdigit():
            yield event.plain_result("用法：/助登仙台 <灵石>（100-1000000，进阶时全服人人有奖）")
            return
        ok, msg = await self.ascension_mgr.donate(player, int(arg.strip()))
        yield event.plain_result(msg)

    @filter.command("修仙群史", "查看昨日修仙界大事记")
    @require_whitelist
    async def handle_chronicle(self, event: MessageEvent):
        msg = await self.chronicle_mgr.handle_history(event)
        async for r in self._board_card(event, msg, "info", "📜 修仙群史", "昨日大事记"):
            yield r

    @filter.command("称号熔炼", "3个同品阶称号熔炼高一品阶：/称号熔炼 <名1> <名2> <名3>")
    @require_whitelist
    async def handle_title_forge(self, event: MessageEvent, arg: str = ""):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        parts = (arg or "").split()
        if not parts:
            msg = await self.title_forge_mgr.handle_board(player, event)
            yield event.plain_result(msg)
            return
        if len(parts) != 3:
            yield event.plain_result("用法：/称号熔炼 <名1> <名2> <名3>（3 个已拥有的同品阶称号）")
            return
        ok, msg = await self.title_forge_mgr.forge(player, parts[0], parts[1], parts[2])
        yield event.plain_result(msg)

    @filter.command("求签", "每日求签，运势影响当日收益")
    @require_whitelist
    async def handle_fortune_draw(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        ok, msg = await self.fortune_mgr.draw(player)
        yield event.plain_result(msg)

    @filter.command("今日运势", "查看今日所求之签")
    @require_whitelist
    async def handle_fortune_today(self, event: MessageEvent):
        player = await self.db.get_player_by_id(event.get_sender_id())
        if not player:
            yield event.plain_result("❌ 道友尚未踏入仙途。")
            return
        msg = await self.fortune_mgr.handle_today(player, event)
        yield event.plain_result(msg)


    @filter.command("仙界管理", "管理员工具：查玩家/发灵石/重置状态/公告")
    @require_whitelist
    async def handle_admin_tool(self, event: MessageEvent):
        if not self._check_boss_admin(event):
            yield event.plain_result("❌ 你没有管理员权限！")
            return

        # 1. 被 @ 的目标：走框架 mentions（openid 不是纯数字），并兼容道号 / 数字 ID
        at_id = await resolve_target_id(self.db, event, "")

        # 2. 暴力提取纯文本，防止 @ 组件剥离导致错位
        try:
            raw_text = event.get_plain_text()
        except AttributeError:
            raw_text = event.get_message_str() or ""

        idx = raw_text.find("仙界管理")
        if idx != -1:
            args_str = raw_text[idx + 4:].strip()
        else:
            args_str = raw_text.strip()

        parts = args_str.split()
        clean_parts = [p for p in parts if p.strip()]

        if not clean_parts:
            yield event.plain_result("❌ 请提供子指令。例如：/仙界管理 发灵石 12345 1000")
            return
            
        sub = clean_parts[0]
        arg1 = clean_parts[1] if len(clean_parts) > 1 else ""
        arg2 = clean_parts[2] if len(clean_parts) > 2 else ""

        # ================= 查玩家 =================
        if sub == "查玩家":
            target = None
            # 兼容 @查询
            if at_id and not arg1:
                target = await self.db.get_player_by_id(at_id)
            elif arg1:
                if arg1.isdigit() or (arg1.startswith("@") and arg1[1:].isdigit()):
                    target = await self.db.get_player_by_id(arg1.lstrip("@"))
                else:
                    target = await self.db.get_player_by_name(arg1)
            
            if not target:
                yield event.plain_result("❌ 未找到该玩家。")
                return
                
            user_cd = await self.db.ext.get_user_cd(target.user_id)
            loan = await self.db.ext.get_active_loan(target.user_id)
            status = UserStatus.get_name(user_cd.type) if user_cd else "空闲"
            yield event.plain_result(
                f"🔍 玩家数据\n"
                f"━━━━━━━━━━━━━━━\n"
                f"道号：{target.user_name or '无名道友'}\n"
                f"职业/境界：{target.cultivation_type} / {target.get_level(self.config_manager)}\n"
                f"修为：{target.experience:,}\n"
                f"灵石：{target.gold:,}\n"
                f"功德/业力：{getattr(target, 'karma', 0):+d}\n"
                f"生活职业：{getattr(target, 'life_skill', '') or '无'}\n"
                f"状态：{status} / {target.state}\n"
                f"转生次数：{target.reincarnation_count}\n"
                f"贷款：{('本金 ' + format(loan['principal'], ',') + ' 灵石') if loan else '无'}"
            )
            return

        # ================= 发灵石 =================
        elif sub == "发灵石":
            target_id = ""
            amount_str = ""
            
            if arg1 == "全体":
                target_id = "全体"
                amount_str = arg2
            elif at_id:
                # 如果有 @，说明是给被艾特的人发
                target_id = at_id
                # 不管 @ 有没有被文本解析吃掉，参数最后一位必然是金额
                if len(clean_parts) >= 2:
                    amount_str = clean_parts[-1]
            elif arg1.isdigit() or (arg1.startswith("@") and arg1[1:].isdigit()):
                # 纯数字 ID
                target_id = arg1.lstrip("@")
                amount_str = arg2
            elif arg1:
                # 尝试按道号查询
                target = await self.db.get_player_by_name(arg1)
                if target:
                    target_id = target.user_id
                    amount_str = arg2
                else:
                    yield event.plain_result("❌ 未找到该玩家。")
                    return
            
            if not target_id or not amount_str:
                yield event.plain_result("❌ 参数格式错误。用法：/仙界管理 发灵石 <玩家ID/道号/@玩家/全体> <数量>")
                return
                
            try:
                amount = int(amount_str)
            except ValueError:
                yield event.plain_result("❌ 灵石数量必须是整数。")
                return
            # 钳制：负数发全体会把全服灵石清零，超大数据会破坏经济；单次上限 10 亿
            if amount == 0 or abs(amount) > 1_000_000_000:
                yield event.plain_result("❌ 灵石数量需为非零且绝对值不超过 10 亿的整数。")
                return

            # --- 全体发放逻辑 ---
            if target_id == "全体":
                # v7.5：全体只允许「发放」（正数）。负数会一次抹平全服身家（gold=MAX(0, gold-N)），
                # 属于高危操作 —— 要扣全服请走后门脚本，不要让它成为一条误触指令。
                if amount < 0:
                    yield event.plain_result(
                        "❌ 「全体」只支持发放正数灵石。\n"
                        "💡 扣减请单独指定玩家（/仙界管理 发灵石 <ID/道号> -数量）。")
                    return
                cur = await self.db.conn.execute(
                    "UPDATE players SET gold = MAX(0, gold + ?)", (amount,))
                await self.db.conn.commit()
                _logger.info(
                    f"【修仙插件】管理员 {event.get_sender_id()} 向全体发放 {amount:,} 灵石，"
                    f"影响 {getattr(cur, 'rowcount', '?')} 名玩家")
                yield event.plain_result(f"✅ 已向 **全体玩家** 发放 +{amount:,} 灵石。")
                return
                
            # --- 单人发放逻辑 ---
            else:
                target = await self.db.get_player_by_id(target_id)
                if not target:
                    yield event.plain_result("❌ 没有找到该玩家。")
                    return
                
                await self.db.add_player_gold(target_id, amount)
                sign = "+" if amount >= 0 else ""
                yield event.plain_result(f"✅ 已向【{target.user_name or '无名道友'}】{sign}{amount:,} 灵石。")
                return

        # ================= 重置状态 =================
        elif sub == "发称号":
            # /仙界管理 发称号 <ID或@> <称号名>
            target_id = await self._extract_at_target(event, arg1)
            tid = target_id or (arg1 if arg1.isdigit() else "")
            title_name = arg2.strip()
            if not tid or not title_name:
                yield event.plain_result("用法：/仙界管理 发称号 <ID或@玩家> <称号名>")
                return
            target = await self.db.get_player_by_id(tid)
            if not target:
                yield event.plain_result("❌ 未找到该玩家。")
                return
            # grant_manual 返回提示文本（str），内部已自行落库
            tmsg = await self.title_hooks.grant_manual(target, title_name)
            if tmsg:
                yield event.plain_result(f"✅ 已授予玩家 {tid} 称号{tmsg}")
            else:
                yield event.plain_result(f"❌ 称号【{title_name}】不存在于称号库或已拥有。/称号图鉴 查看全部")
            return

        elif sub == "运营":
            # v3.24.0 参与度面板：今日指令调用 Top20（玩法调参的数据依据）
            today = time.strftime("%Y%m%d")
            async with self.db.conn.execute(
                "SELECT key, value FROM system_config WHERE key LIKE ? ORDER BY CAST(value AS INTEGER) DESC LIMIT 20",
                (f"stats_cmd_%_{today}",)
            ) as cursor:
                rows = await cursor.fetchall()
            if not rows:
                yield event.plain_result("📊 今日暂无指令调用数据。")
                return
            lines = [f"📊【今日指令热度 Top{len(rows)}】", "━━━━━━━━━━━━━━━"]
            for key, val in rows:
                name = key[len("stats_cmd_"):-len(f"_{today}")]
                lines.append(f"  {val} 次 · {name}")
            yield event.plain_result("\n".join(lines))
            return

        elif sub == "清冷却":
            # /仙界管理 清冷却 <ID> —— 清历练疲劳/决斗/押镖等玩家侧CD
            if not arg1.isdigit():
                yield event.plain_result("用法：/仙界管理 清冷却 <玩家ID>")
                return
            cleaned = 0
            async with self.db.conn.execute(
                "SELECT key FROM system_config WHERE key LIKE ? OR key LIKE ? OR key LIKE ? OR key LIKE ? "
                "OR key LIKE ? OR key LIKE ? OR key LIKE ? OR key LIKE ? OR key LIKE ?",
                (
                    f"adv_cd_{arg1}_%", f"escort_cd_{arg1}", f"duel_pair_{arg1}_%", f"duel_pair_%_{arg1}",
                    f"escort_rob_cd_{arg1}",          # 劫镖冷却
                    f"sect_battle_cd_{arg1}",         # 大比冷却
                    f"sect_battle_daily_{arg1}",      # 大比每日次数
                    f"bounty_abandon_cd_{arg1}",      # 放弃悬赏冷却
                    f"rebirth_last_{arg1}",           # 弃道重修冷却
                )
            ) as cursor:
                rows = await cursor.fetchall()
            for (k,) in rows:
                await self.db.ext.set_system_config(k, "")
                cleaned += 1
            yield event.plain_result(f"✅ 已清理玩家 {arg1} 的 {cleaned} 项冷却。")
            return

        elif sub == "重置状态":
            target_id = at_id if at_id else arg1.lstrip("@")
            if not target_id:
                yield event.plain_result("❌ 请指定要重置状态的玩家。")
                return
                
            target = await self.db.get_player_by_id(target_id)
            if not target:
                yield event.plain_result("❌ 没有找到该玩家。")
                return
                
            await self.db.ext.set_user_busy(target_id, UserStatus.IDLE, 0, extra_data={})
            await self.db.update_player_fields(target_id, state="空闲", cultivation_start_time=0)
            yield event.plain_result(f"✅ 已重置【{target.user_name or '无名道友'}】的卡死状态。")
            return

        # ================= 公告 =================
        elif sub == "封禁":
            # /仙界管理 封禁 <ID/道号/@玩家> —— 写入 admin_ban_{uid}，player_required 全局拦截
            ban_target = at_id or (arg1.lstrip("@") if arg1 and (arg1.isdigit() or arg1.startswith("@")) else None)
            if not ban_target:
                t = await self.db.get_player_by_name(arg1) if arg1 else None
                ban_target = t.user_id if t else None
            if not ban_target:
                yield event.plain_result("用法：/仙界管理 封禁 <ID/道号/@玩家>")
                return
            await self.db.ext.set_system_config(f"admin_ban_{ban_target}", "1")
            yield event.plain_result(f"⛔ 已封禁玩家 {ban_target}（所有玩家指令将被拦截）。/仙界管理 解封 可解除。")
            return

        elif sub == "解封":
            unban_target = at_id or (arg1.lstrip("@") if arg1 and (arg1.isdigit() or arg1.startswith("@")) else None)
            if not unban_target:
                t = await self.db.get_player_by_name(arg1) if arg1 else None
                unban_target = t.user_id if t else None
            if not unban_target:
                yield event.plain_result("用法：/仙界管理 解封 <ID/道号/@玩家>")
                return
            await self.db.ext.set_system_config(f"admin_ban_{unban_target}", "")
            yield event.plain_result(f"✅ 已解除玩家 {unban_target} 的封禁。")
            return

        elif sub == "深查":
            # /仙界管理 深查 <ID/道号/@玩家> —— 跨系统深度画像
            deep_target = None
            if at_id and not arg1:
                deep_target = await self.db.get_player_by_id(at_id)
            elif arg1:
                deep_target = (
                    await self.db.get_player_by_id(arg1.lstrip("@"))
                    if (arg1.isdigit() or arg1.startswith("@"))
                    else await self.db.get_player_by_name(arg1)
                )
            if not deep_target:
                yield event.plain_result("❌ 未找到该玩家。")
                return
            uid = deep_target.user_id
            try:
                # v3.25.5 修复：_load_owned 是同步方法，await 它会抛 TypeError 被吞掉，深查称号恒为 0
                owned_titles = self.title_mgr._load_owned(deep_target)
            except Exception:
                owned_titles = {}
            partner = await self.marriage_mgr.get_partner_id(uid)
            partner_name = ""
            if partner:
                pp = await self.db.get_player_by_id(partner)
                partner_name = (pp.user_name if pp else "") or partner[:8]
            jade = await self.samsara_mgr.get_jade(uid)
            banned = await self.db.ext.get_system_config(f"admin_ban_{uid}") == "1"
            import json as _dj
            try:
                ring = list(_dj.loads(deep_target.storage_ring_items or "{}").items())[:5]
                ring_txt = "、".join(f"{k}x{v}" for k, v in ring) or "空"
            except Exception:
                ring_txt = "?"
            yield event.plain_result(
                f"🔬 深度档案 · {deep_target.user_name or '无名道友'}\n"
                f"━━━━━━━━━━━━━━━\n"
                f"境界/修为：{deep_target.get_level(self.config_manager)} / {deep_target.experience:,}\n"
                f"灵石/转生：{deep_target.gold:,} / {deep_target.reincarnation_count} 周\n"
                f"称号图鉴：{len(owned_titles)} 个\n"
                f"结契道侣：{partner_name or '无'}\n"
                f"轮回玉：{jade:,}\n"
                f"储物戒（前5）：{ring_txt}\n"
                f"封禁状态：{'⛔ 已封禁' if banned else '正常'}"
            )
            return

        elif sub == "补偿":
            # /仙界管理 补偿 <灵石> <修为> [全体|ID|道号/@] —— 附信箱通知
            try:
                c_gold = int(arg1) if arg1.isdigit() else -1
                c_exp = int(arg2) if arg2.isdigit() else -1
            except ValueError:
                c_gold = c_exp = -1
            if c_gold <= 0 or c_exp < 0:
                yield event.plain_result("用法：/仙界管理 补偿 <灵石> <修为> [全体|ID/@/道号]（灵石>0）")
                return
            rest_parts = clean_parts[3:]
            tgt = rest_parts[0] if rest_parts else "全体"
            reason = " ".join(rest_parts[1:]) or "管理员补偿"
            if tgt == "全体":
                ids = await self.db.get_all_player_ids()
                await self.db.conn.execute(
                    "UPDATE players SET gold = gold + ?, experience = experience + ?",
                    (c_gold, c_exp)
                )
                await self.db.conn.commit()
                _logger.info(
                    f"【修仙插件】管理员 {event.get_sender_id()} 全服补偿 {c_gold:,} 灵石 + {c_exp:,} 修为"
                    f"（{len(ids)} 名玩家，理由：{reason}）")
                yield event.plain_result(f"✅ 已向全服 {len(ids)} 名玩家补偿：{c_gold:,} 灵石 + {c_exp:,} 修为（理由：{reason}）。")
                return
            if tgt.startswith("@"):
                tgt = tgt[1:]
            tp = await self.db.get_player_by_id(tgt) if tgt.isdigit() else await self.db.get_player_by_name(tgt)
            if not tp:
                yield event.plain_result("❌ 未找到该玩家。")
                return
            await self.db.add_player_gold(tp.user_id, c_gold)
            await self.db.add_player_exp(tp.user_id, c_exp)
            try:
                from .managers.enhance_systems import MailboxManager
                await MailboxManager(self.db).send(tp.user_id, "天道补偿", f"你收到补偿：{c_gold:,} 灵石 + {c_exp:,} 修为（{reason}）。")
            except Exception:
                pass
            yield event.plain_result(f"✅ 已补偿 {tp.user_name or tp.user_id}：{c_gold:,} 灵石 + {c_exp:,} 修为（已寄信通知）。")
            return

        elif sub == "玩法状态":
            # 一键总览全部周期玩法的关键状态（只读）
            lines = ["🎛️【玩法状态总览】", "━━━━━━━━━━━━━━━"]
            try:
                st = await self.season_mgr._load_state()
                if st:
                    remain = max(0, int((float(st.get("end_ts", 0)) - time.time()) // 86400))
                    lines.append(f"🏆 天骄榜：第 {st.get('season_no', 1)} 届 · 剩 {remain} 天")
            except Exception:
                pass
            try:
                a_stage = await self.db.ext.syscfg_get_number("ascension_stage")
                a_funds = await self.db.ext.syscfg_get_number("ascension_funds")
                lines.append(f"⛩️ 登仙台：第 {a_stage}/6 阶 · 累计 {a_funds:,} 灵石")
            except Exception:
                pass
            try:
                au = await self.db.ext.get_system_config("loot_auction_state")
                if au:
                    import json as _aj
                    aud = _aj.loads(au)
                    lines.append(f"🔨 拍卖行：{'进行中（截止 ' + time.strftime('%H:%M', time.localtime(aud.get('end_ts', 0))) + '）' if aud.get('open') else '空闲'}")
                else:
                    lines.append("🔨 拍卖行：空闲")
            except Exception:
                pass
            try:
                tr = await self.db.ext.get_system_config("treasure_active")
                if tr:
                    import json as _aj2
                    trd = _aj2.loads(tr)
                    lines.append(f"🌈 天材地宝：{trd.get('name')}（{'已被夺' if trd.get('claimed') else '现世中'}）")
                else:
                    lines.append("🌈 天材地宝：无现世")
            except Exception:
                pass
            try:
                tnm = await self.tournament_mgr._load_state()
                if tnm:
                    lines.append(f"⚔️ 斗法台：{tnm.get('phase')} · 报名 {len(tnm.get('players', []))} 人")
            except Exception:
                pass
            try:
                tide = await self.db.ext.get_system_config("tide_active")
                lines.append(f"🌑 魔潮：{'肆虐中' if tide == '1' else '平静'}")
            except Exception:
                pass
            lines.append("━━━━━━━━━━━━━━━")
            lines.append("💡 发送 /仙界管理 查看 全部管理指令")
            yield event.plain_result("\n".join(lines))
            return

        elif sub == "经济面板":
            # SQL 聚合：全服经济与活跃度一览
            async with self.db.conn.execute(
                "SELECT COUNT(*), SUM(gold), MAX(gold) FROM players"
            ) as cursor:
                total_players, total_gold, max_gold = await cursor.fetchone()
            try:
                async with self.db.conn.execute("SELECT SUM(balance) FROM bank_accounts") as cursor:
                    bank_sum = await cursor.fetchone()
                bank_sum = bank_sum[0] or 0
            except Exception:
                bank_sum = 0
            today = time.strftime("%Y%m%d")
            try:
                async with self.db.conn.execute(
                    "SELECT SUM(CAST(value AS INTEGER)) FROM system_config WHERE key LIKE ?",
                    (f"stats_cmd_%_{today}",)
                ) as cursor:
                    active_cmds = await cursor.fetchone()
                active_cmds = active_cmds[0] or 0
            except Exception:
                active_cmds = 0
            yield event.plain_result(
                f"💰【经济面板】\n"
                f"━━━━━━━━━━━━━━━\n"
                f"注册修士：{total_players or 0}\n"
                f"流通灵石：{(total_gold or 0):,}\n"
                f"首富持有：{(max_gold or 0):,}\n"
                f"银行存款：{bank_sum:,}\n"
                f"今日指令调用：{active_cmds:,} 次\n"
                f"━━━━━━━━━━━━━━━\n"
                f"💡 通胀预警线：流通灵石接近全服日产出×30 时应收紧回收口"
            )
            return

        elif sub == "设境界":
            # /仙界管理 设境界 <ID/道号/@> <境界等级> —— 直接改写 level_index（谨慎使用）
            lv_target = at_id or (arg1.lstrip("@") if arg1 and (arg1.isdigit() or arg1.startswith("@")) else None)
            if not lv_target and arg1:
                tp = await self.db.get_player_by_name(arg1)
                lv_target = tp.user_id if tp else None
            lv_num = int(arg2) if arg2.isdigit() else -1
            level_data = self.config_manager.get_level_data("灵修")
            if not lv_target or not (0 <= lv_num < len(level_data)):
                yield event.plain_result(f"用法：/仙界管理 设境界 <ID/道号/@> <0-{len(level_data) - 1}>")
                return
            tp2 = await self.db.get_player_by_id(lv_target)
            if not tp2:
                yield event.plain_result("❌ 未找到该玩家。")
                return
            old_name = tp2.get_level(self.config_manager)
            # 修为同步到该境界门槛，避免立即被突降的判定卡住
            need_exp = level_data[lv_num].get("exp_needed", 0)
            await self.db.update_player_fields(
                lv_target, level_index=lv_num,
                experience=max(tp2.experience, need_exp),
            )
            new_name = level_data[lv_num]["level_name"]
            yield event.plain_result(f"✅ 已将 {tp2.user_name or lv_target} 从【{old_name}】改为【{new_name}】（修为已补至门槛）。")
            return

        elif sub == "公告":
            # 公告直接把后面的所有内容拼接
            text = " ".join(clean_parts[1:]).strip()
            if not text:
                yield event.plain_result("用法：/仙界管理 公告 <文本>")
                return
            await self._broadcast_world_boss_spawn(f"📜【仙界公告】\n{text}")
            yield event.plain_result("✅ 公告已广播。")
            return

        yield event.plain_result(
            "🛠️ 仙界管理工具\n"
            "━━━━━━━━━━━━━━━\n"
            "【玩家管理】\n"
            "/仙界管理 查玩家 <ID/道号/@玩家>\n"
            "/仙界管理 深查 <ID/道号/@玩家> (跨系统深度档案)\n"
            "/仙界管理 封禁 <ID/道号/@玩家> / 解封 <...>\n"
            "/仙界管理 设境界 <ID/道号/@玩家> <0-35>\n"
            "/仙界管理 清冷却 <ID>\n"
            "/仙界管理 重置状态 <ID/@玩家>\n"
            "【经济与运营】\n"
            "/仙界管理 发灵石 <ID/道号/@玩家/全体> <数量>\n"
            "/仙界管理 发称号 <ID/@玩家> <称号名>\n"
            "/仙界管理 补偿 <灵石> <修为> [全体|ID|@|道号] (附信箱通知)\n"
            "/仙界管理 运营 (今日指令热度Top20)\n"
            "/仙界管理 经济面板 (全服流通/存款/活跃)\n"
            "/仙界管理 玩法状态 (赛季/登仙台/拍卖/Boss/魔潮一览)\n"
            "【全服】\n"
            "/仙界管理 公告 <文本>"
        )


# =====================================================================
# ElainaBot v2 引导（迁移适配层）
# 将 XiuXianPlugin 注册到 ElainaBot 框架：
#   1) __plugin_meta__ 声明元信息
#   2) 从 ctx.ensure_config 读取 YAML 配置
#   3) 实例化 XiuXianPlugin 单例
#   4) 把 filter.command 记录的 272 条指令注册为 @handler
#   5) 接线 @on_load / @on_unload 生命周期
# =====================================================================

__plugin_meta__ = {
    'name': '模拟修仙',
    'author': '云兮 (三改) / xiaojuwa (原作) / ElainaBot v2 迁移',
    'description': '文字修仙放置游戏：从凡人到飞升的完整仙途（272 条指令）。',
    'version': 'v3.55.1',
    'license': 'AGPL-3.0',
}

import inspect as _inspect

from .compat.api import PluginConfig, logger as _logger
from .compat.api.star import Context as _ShimContext
from .compat.api.event import (
    MessageEvent as _ShimEvent,
    build_command_pattern as _build_pattern,
    get_command_registry as _get_registry,
)
from core.plugin.decorators import handler, on_load, on_unload
import core.plugin.context as _plugin_context

# 框架在插件加载完成后会把 core.plugin.context.ctx 置回 None（_finalize_plugin 里做的），
# 因此所有运行时（HTTP 接口、定时任务）要用到的能力必须在导入期捕获一份引用。
_PLUGIN_CTX = _plugin_context.ctx


_CONF_SCHEMA_FILE = Path(__file__).parent / "_conf_schema.json"
_CONF_SCHEMA_CACHE: dict = {}


def load_conf_schema() -> dict:
    """读取插件根目录的 _conf_schema.json（沿用原 AstrBot 版 schema）。

    该文件是配置的唯一事实来源：
      - 生成默认值（_schema_defaults）
      - 生成 Web 配置页的表单（类型 / 说明 / 分组标题）
    """
    if _CONF_SCHEMA_CACHE:
        return _CONF_SCHEMA_CACHE
    try:
        with open(_CONF_SCHEMA_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            _CONF_SCHEMA_CACHE.update(data)
    except Exception as e:  # pragma: no cover
        _logger.warning(f"【修仙插件】配置 schema 读取失败（将使用最小默认值）: {e}")
    return _CONF_SCHEMA_CACHE


def _schema_defaults() -> dict:
    """从 schema 生成 {分组: {键: 默认值}}。"""
    defaults: dict = {}
    for group, meta in load_conf_schema().items():
        items = (meta or {}).get("items") or {}
        group_defaults = {}
        for key, item in items.items():
            item = item or {}
            group_defaults[key] = item.get("default")
        defaults[group] = group_defaults
    # DATABASE_FILE 保持"留空自动探测"的语义：库名由 __init__ 里按老库存在与否决定，
    # 避免把老用户强制切到空库（schema 里的默认库名只作为配置页提示文案）。
    defaults.setdefault("FILES", {})["DATABASE_FILE"] = ""
    return defaults


def _deep_merge(base: dict, override: dict) -> dict:
    """递归合并：override 优先；只对 dict 递归，其它类型（含 list）整体覆盖。"""
    result = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _migrate_legacy_keys(current: dict) -> bool:
    """把历史键迁移到 schema 中的新位置。返回是否发生了改动。"""
    changed = False
    # v3.55.2：SHOP_REFRESH_HOURS -> VALUES.PAVILION_REFRESH_HOURS（原版 schema 的归属）
    if "SHOP_REFRESH_HOURS" in current:
        values = current.setdefault("VALUES", {})
        if isinstance(values, dict) and "PAVILION_REFRESH_HOURS" not in values:
            values["PAVILION_REFRESH_HOURS"] = current.pop("SHOP_REFRESH_HOURS")
            changed = True
        else:
            current.pop("SHOP_REFRESH_HOURS", None)
            changed = True
    return changed


def _load_config() -> dict:
    """读取插件配置：schema 默认值 + data/config.yaml 覆盖。

    注意：ElainaBot 的 ctx.ensure_config() 只补齐第一层键，不会递归合并嵌套分组，
    因此这里自己做「递归合并 + 回写」，保证原版 14 组 79 项配置全部到位。
    """
    defaults = _schema_defaults()
    current: dict = {}
    try:
        current = _PLUGIN_CTX.read_config() or {}
        if not isinstance(current, dict):
            current = {}
    except Exception as e:  # pragma: no cover
        _logger.warning(f"【修仙插件】读取配置失败，使用 schema 默认值: {e}")

    migrated = _migrate_legacy_keys(current)
    merged = _deep_merge(defaults, current)
    if migrated or merged != current:
        try:
            _PLUGIN_CTX.save_config(merged)
        except Exception as e:  # pragma: no cover
            _logger.warning(f"【修仙插件】配置回写失败（不影响本次运行）: {e}")
    return merged


def save_config(values: dict) -> dict:
    """保存配置（Web 配置页用）：按 schema 归一化类型后写回 data/config.yaml。

    只覆盖 schema 里声明的键；配置文件里的其它自定义键/分组（如历史遗留的 BANK 块）
    原样保留，避免面板保存时把用户手写的内容抹掉。
    """
    schema = load_conf_schema()
    try:
        existing = _PLUGIN_CTX.read_config() or {}
        if not isinstance(existing, dict):
            existing = {}
    except Exception:
        existing = {}

    result = dict(existing)
    for group, meta in schema.items():
        items = (meta or {}).get("items") or {}
        raw_group = (values or {}).get(group)
        if not isinstance(raw_group, dict):
            raw_group = {}
        current_group = result.get(group)
        merged_group = dict(current_group) if isinstance(current_group, dict) else {}
        for key, item in items.items():
            item = item or {}
            default = item.get("default")
            merged_group[key] = _coerce_value(raw_group.get(key, default), item.get("type"), default)
        result[group] = merged_group
    _PLUGIN_CTX.save_config(result)
    return result


def _coerce_value(value, value_type, default):
    """按 schema 声明的类型做一次宽松归一化，脏数据回退默认值。"""
    try:
        if value_type == "bool":
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "on", "是", "开")
            return bool(value)
        if value_type == "int":
            return int(value)
        if value_type == "float":
            return float(value)
        if value_type == "list":
            if isinstance(value, list):
                return value
            if isinstance(value, str):
                text = value.strip()
                if not text:
                    return []
                if text[0] in "[{":
                    return json.loads(text)
                return [t.strip() for t in re.split(r"[,，\\s]+", text) if t.strip()]
            return default if default is not None else []
        if value_type == "string":
            return "" if value is None else str(value)
    except Exception:
        return default
    return value if value is not None else default


def _parse_command_args(func, remaining: str, mention_offset: bool = False) -> dict:
    """把指令后文本按方法签名映射为关键字参数。

    与 AstrBot filter.command 语义对齐：
      - 单参数  -> 整段剩余文本
      - 多参数  -> 按空白切分，最后一个参数接收剩余全部

    mention_offset：消息里存在真正的 @提及（框架的 mentions）时为 True。
    因为 ElainaBot 会把 @ 从正文里剥掉，像「/职位变更 @人 1」这种
    「@目标 + 参数」的签名，切分后会整体错位（1 被当成 target），
    这里补一个占位 token 让位置重新对齐。
    """
    target = func
    while hasattr(target, "__wrapped__"):
        target = target.__wrapped__
    try:
        params = [p.name for p in _inspect.signature(target).parameters.values()
                  if p.name not in ("self", "event")]
    except (ValueError, TypeError):
        params = []
    if not params:
        return {}
    remaining = (remaining or "").strip()
    if len(params) == 1:
        return {params[0]: remaining}
    tokens = remaining.split()
    if mention_offset and len(params) >= 2:
        tokens = ["", *tokens]
    out = {}
    n = len(params)
    for i in range(n - 1):
        out[params[i]] = tokens[i] if i < len(tokens) else ""
    out[params[n - 1]] = " ".join(tokens[n - 1:]) if len(tokens) >= n else ""
    return out


# =====================================================================
# 回复增强：@指令触发者 + 文本里的指令变成可点击蓝字 + 常用指令快捷按钮
#
# 依据 ElainaBot 框架文档（5.3 / 5.4）与官方 system 插件用法：
#   - 默认 message.use_markdown=True，回复走 msg_type=2 原生 Markdown
#   - <@{openid}>                          → @ 指定用户
#   - <qqbot-cmd-input text="/指令" show="显示文字" /> → 蓝字可点击，点了直接发出该指令
#   - event.reply(content, buttons=[...])  → 底部快捷键盘（type=2 为“输入型”按钮，点击即发送）
# =====================================================================

def _use_markdown(appid) -> bool:
    try:
        from core.base.config import cfg as _fw_cfg
        return bool(_fw_cfg.get_bot_setting(appid, 'message.use_markdown', True))
    except Exception:
        return True


def _known_commands() -> set:
    """当前注册的全部指令名（用于判断哪些 /xxx 才转成可点击标签）。"""
    try:
        return {e["cmd"] for e in _get_registry()}
    except Exception:
        return set()


def _linkify_commands(text: str) -> str:
    """把正文里形如 /签到 的指令换成可点击蓝字。

    只转换「注册表里真实存在」的指令名，避免把「血量 100/200」这类误伤。
    具体实现（含「反引号包住的指令先去掉反引号」）在 utils/markdown_cmds.py，
    这样纯字符串逻辑可以脱离框架单测。
    """
    if not text or '/' not in text:
        return text
    from .utils.markdown_cmds import linkify_commands as _impl
    return _impl(text, _known_commands())


def _mention_prefix(raw_event) -> str:
    """群聊里 @ 触发指令的道友（私聊不 @）。"""
    try:
        if not getattr(raw_event, "is_group", False):
            return ""
        uid = getattr(raw_event, "user_id", None) or getattr(raw_event, "user_openid", None)
        if not uid:
            return ""
        return f"<@{uid}>"
    except Exception:
        return ""


# 常用指令的快捷按钮（type=2 输入型：点击即把 data 作为消息发出；enter=True 免二次确认）
_BUTTON_MAP = {
    "修仙帮助": [["签到", "我的信息", "一键日常"], ["闭关", "突破信息", "任务榜"]],
    "我的信息": [["闭关", "突破信息"], ["储物戒", "我的装备", "签到"]],
    "闭关": [["出关", "我的信息"]],
    "出关": [["我的信息", "突破信息"], ["接取任务 玄", "修仙帮助"]],
    "签到": [["我的信息", "一键日常"], ["任务榜", "悬赏令"]],
    "突破信息": [["突破", "我的信息"]],
    "突破": [["我的信息", "突破信息"]],
    "任务榜": [["接取任务 黄", "接取任务 玄"], ["领取任务奖励", "我的信息"]],
    "悬赏令": [["悬赏状态", "我的信息"]],
    "丹阁": [["丹药背包", "百宝阁", "器阁"]],
    "器阁": [["我的装备", "丹阁", "百宝阁"]],
    "百宝阁": [["储物戒", "丹阁", "器阁"]],
    "储物戒": [["我的装备", "丹药背包"], ["搜索物品", "修仙帮助"]],
    "我的装备": [["储物戒", "强化", "洗练"]],
    "银行": [["领取利息", "我的信息"]],
    "宗门列表": [["我的宗门", "创建宗门"]],
    "我的宗门": [["宗门任务", "宗门建筑", "贡献商店"]],
    "秘境列表": [["秘境词缀", "我的信息"]],
    "镇妖塔": [["镇妖塔扫荡", "镇妖塔榜"]],
    "除妖": [["除妖信息", "妖兽图鉴"]],
    "修仙天气": [["仙界黄历", "求签"]],
    "仙界黄历": [["修仙天气", "求签"]],
    "求签": [["今日运势", "修仙天气"]],
    "灵兽派遣": [["灵兽归来", "我的灵兽"]],
    "科举": [["我的信息", "修仙帮助"]],
    # 排行榜：互相跳转
    "境界排行": [["战力排行", "灵石排行"], ["宗门排行", "我的信息"]],
    "战力排行": [["境界排行", "灵石排行"], ["宗门排行", "我的信息"]],
    "灵石排行": [["境界排行", "战力排行"], ["存款排行", "我的信息"]],
    "宗门排行": [["贡献排行", "宗门列表"], ["境界排行", "我的信息"]],
    "存款排行": [["灵石排行", "银行"], ["境界排行", "我的信息"]],
    "贡献排行": [["宗门排行", "贡献商店"], ["我的信息", "修仙帮助"]],
    # 图鉴类
    "妖兽图鉴": [["除妖", "除妖信息"], ["我的信息", "修仙帮助"]],
    "称号图鉴": [["我的称号", "佩戴称号"], ["我的信息", "修仙帮助"]],
    "丹药图鉴": [["丹药背包", "丹阁"], ["我的信息", "修仙帮助"]],
    "装备图鉴": [["我的装备", "强化"], ["洗练", "修仙帮助"]],
    "收集图鉴": [["称号图鉴", "我的信息"], ["修仙帮助"]],
    "成就": [["成就领取", "我的信息"], ["修仙帮助"]],
    "回忆录": [["我的信息", "仙谱"], ["修仙帮助"]],
    "仙谱": [["境界排行", "战力排行"], ["我的信息"]],
    "我的称号": [["称号图鉴", "佩戴称号"], ["我的信息", "修仙帮助"]],
    "我的灵兽": [["一键喂养灵兽", "灵兽换养", "灵兽派遣"], ["灵兽出战", "我的信息", "修仙帮助"]],
    "喂养灵兽": [["一键喂养灵兽", "我的灵兽"], ["灵兽换养", "灵兽派遣"]],
    "一键喂养灵兽": [["喂养灵兽", "我的灵兽"], ["灵兽换养", "灵兽出战"]],
    "灵兽换养": [["我的灵兽", "一键喂养灵兽"], ["灵兽转移等级", "灵兽派遣"]],
    "灵兽转移等级": [["我的灵兽", "灵兽换养"], ["一键喂养灵兽"]],
    "我的灵田": [["种植", "收获"], ["种子商店", "修仙帮助"]],
    "种子商店": [["买种子", "种植", "我的灵田"], ["收获", "我的信息", "修仙帮助"]],
    "买种子": [["种子商店", "种植", "我的灵田"]],
    "种植": [["种子商店", "收获", "我的灵田"]],
    "收获": [["种子商店", "种植", "我的灵田"]],
    "我的洞天": [["洞天收取", "升级洞天"], ["一键升级洞天", "洞天装修"]],
    "升级洞天": [["一键升级洞天", "洞天收取"], ["我的洞天"]],
    "一键升级洞天": [["我的洞天", "洞天收取"], ["洞天装修"]],
}


# 未在 _BUTTON_MAP 里单独配置的指令，按关键字归类给一组通用按钮，
# 保证「每条指令都有按钮」，而不是只有 40 多条常用指令才有。
_ACTION_RULES = [
    (("闭关", "出关", "突破", "悟道", "修炼", "化身", "洗髓", "丹炉"), ["闭关", "出关", "突破信息"]),
    (("签到", "日常", "收取", "收获", "领取", "解卡", "求签", "运势"), ["一键日常", "我的信息", "签到"]),
    (("排行", "榜", "天梯", "仙谱"), ["境界排行", "战力排行", "我的信息"]),
    (("宗门", "长老", "传位", "踢出", "捐献", "建筑", "灵脉"), ["我的宗门", "宗门任务", "贡献商店"]),
    (("银行", "存", "取灵石", "利息", "贷款", "还款", "流水"), ["银行", "领取利息", "我的信息"]),
    (("丹", "药", "炼", "炉", "火候"), ["丹阁", "丹药背包", "丹药图鉴"]),
    (("装备", "武器", "防具", "强化", "洗练", "储物戒", "取出", "赠予"), ["我的装备", "储物戒", "强化"]),
    (("买", "坊市", "黑市", "商人", "拍卖", "竞拍", "原石", "红包", "竞价"), ["坊市", "丹阁", "储物戒"]),
    (("决斗", "切磋", "心魔", "boss", "Boss", "镇妖塔", "除妖", "妖", "魔潮", "巢穴", "传承", "斗法"), ["我的装备", "我的信息", "天梯"]),
    (("任务", "悬赏", "历练", "秘境", "押镖", "劫镖", "历练", "奇遇"), ["任务榜", "悬赏令", "我的信息"]),
    (("灵田", "种植", "施肥", "杂交", "季节", "灵眼", "洞天", "灵兽", "灵植"), ["一键日常", "我的灵田", "我的洞天"]),
    (("结契", "道侣", "双修", "师徒", "拜师", "出师", "仙灵", "红包", "行善", "功德"), ["我的信息", "修仙帮助"]),
    (("天气", "黄历", "日历", "灵潮", "群史", "回忆录", "成就", "称号"), ["我的信息", "修仙帮助"]),
]
_DEFAULT_ACTIONS = ["我的信息", "一键日常", "修仙帮助"]


def _command_actions(cmd: str) -> list:
    """取该指令的推荐“下一步”指令列表（按钮与卡片蓝字共用同一份）。"""
    rows = _BUTTON_MAP.get(cmd)
    if rows:
        return [label for row in rows for label in row]
    for keywords, actions in _ACTION_RULES:
        if any(k in (cmd or "") for k in keywords):
            return actions
    return _DEFAULT_ACTIONS


def _command_buttons(cmd: str):
    """按触发指令生成快捷键盘（每条指令都有，最多 2 行 × 3 列）。"""
    actions = _command_actions(cmd)[:6]
    rows = [actions[i:i + 3] for i in range(0, len(actions), 3)]
    buttons = []
    for r, row in enumerate(rows):
        buttons.append([
            {"text": label, "data": f"/{label}", "type": 2,
             "style": 4 if (r == 0 and i == 0) else 1,   # 首个按钮蓝底，突出主操作
             "enter": True}
            for i, label in enumerate(row)
        ])
    return buttons or None


async def _reply_text(raw, text: str, cmd: str = "", *, first: bool = True):
    """统一文本回复：@触发者 + 指令可点击 + 快捷按钮。

    first=False 时（同一条指令的后续分段）不再重复 @ 与按钮，避免刷屏。
    v7.0：玩家处于忙碌状态时，把「结束状态」指令前置为按钮第一行，
    并在正文补一行提示，方便新用户一键收尾（空闲时行为与旧版完全一致）。
    """
    if text is None or str(text).strip() == "":
        return
    raw_text = str(text)
    # 回复文案自定义：命中模板则替换（未命中/异常自动回退原文）
    content = _reply_customizer.apply(cmd, raw_text)
    if first:
        try:
            await _reply_customizer.record(
                cmd, raw_text, dynamic_names=(await _caller_name(raw),))
        except Exception:
            pass
    # ===== v7.0 状态退出按钮（忙碌状态才生效）=====
    exit_info = await _state_exit_info(raw) if first else None
    buttons = None
    if first:
        buttons = _prepend_state_exit_row(_state_actions.exit_row_from_info(exit_info),
                                          _command_buttons(cmd))
        state_line = _state_actions.state_exit_line(exit_info, cmd, content)
        if state_line:
            content = f"{content}\n{state_line}"
    if _use_markdown(getattr(raw, "appid", None)):
        # 所有指令：正文里的 /指令 一律转成可点击蓝字
        content = _linkify_commands(content)
        # 正文本身不含指令时，补一行推荐指令（保证每条回复都有可点击蓝字）
        if first and "<qqbot-cmd-input" not in content:
            hint = _card_hint_line(cmd, exit_info)
            if hint:
                content = f"{content}\n{hint}"
        if first:
            prefix = _mention_prefix(raw)
            if prefix:
                content = f"{prefix} {content}"
    elif first:
        prefix = _mention_prefix(raw)
        if prefix:
            # 纯文本模式无法渲染 <@..>，用玩家自己取的道号代替（不用 QQ 昵称）
            content = f"@{await _caller_name(raw)} {content}"
    try:
        if buttons:
            await raw.reply(content, buttons=buttons)
        else:
            await raw.reply(content)
    except Exception as e:  # 按钮/标签不被客户端支持时降级为纯文本
        _logger.warning(f"【修仙插件】富文本回复失败，降级纯文本: {e}")
        # 按钮行数被客户端拒绝时，去掉普通行只留退出按钮再试一次
        if buttons and len(buttons) > 2:
            try:
                await raw.reply(content, buttons=buttons[:1])
                return
            except Exception:
                pass
        await raw.reply(str(text))


def _state_exit_enabled() -> bool:
    """配置开关：状态退出按钮（默认开）。"""
    try:
        group = _plugin.config.get("INTERACTION", {}) or {}
        value = group.get("STATE_EXIT_BUTTON", True)
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on", "是", "开")
        return bool(value)
    except Exception:
        return True


async def _state_exit_info(raw):
    """取触发者当前状态的退出指令信息；空闲/未开开关/异常一律 None。"""
    if not _state_exit_enabled():
        return None
    try:
        uid = getattr(raw, "user_id", None) or getattr(raw, "user_openid", None)
        if not uid:
            return None
        return await _state_actions.state_exit_info(_plugin.db, uid)
    except Exception:
        return None


def _prepend_state_exit_row(exit_row, buttons):
    """把「结束状态」行放到快捷按钮最前面（总行数 ≤3，重复标签自动去掉）。"""
    if not exit_row:
        return buttons
    exit_labels = {b.get("text") for b in exit_row}
    rows = []
    for row in (buttons or []):
        kept = [b for b in row if b.get("text") not in exit_labels]
        if kept:
            rows.append(kept)
    rows = rows[:2]                     # 普通按钮最多保留 2 行，合计 ≤3 行
    return [exit_row] + rows


async def _caller_name(raw_event) -> str:
    """发指令玩家的道号（玩家身份唯一标识，不用 QQ 昵称）。"""
    try:
        uid = getattr(raw_event, "user_id", None) or getattr(raw_event, "user_openid", None)
        if uid:
            player = await _plugin.db.get_player_by_id(str(uid))
            if player and getattr(player, "user_name", ""):
                return player.user_name
    except Exception:
        pass
    return "道友"


async def _send_result(shim_event, result):
    """消费 handler 产生的文本/图片结果并发送。"""
    if result is None:
        return
    kind = getattr(result, "kind", None)
    raw = shim_event._raw
    if kind == "image":
        path = getattr(result, "path", None)
        if path:
            await _send_image(raw, path, getattr(shim_event, "_cmd", ""),
                              first=not getattr(shim_event, "_mentioned", False))
            shim_event._mentioned = True      # 卡片上已 @ 过，后续文本不再重复 @
        return
    # @ 与快捷按钮只挂在「第一条文本」上：图片卡片不计入，
    # 这样「先发卡片再发文字」的指令也能正常 @ 到触发者（且不重复 @）
    first_text = not getattr(shim_event, "_mentioned", False)
    await _reply_text(raw, str(getattr(result, "text", result)),
                      getattr(shim_event, "_cmd", ""), first=first_text)
    shim_event._mentioned = True


_CARD_MEDIA_CACHE = {}   # {卡片缓存键: qqbot-media:// 引用}


def _card_cache_key(path, data) -> str:
    """卡片缓存键：文件用 路径+大小+mtime，字节用长度+首尾字节。"""
    try:
        if isinstance(path, str) and not path.startswith(("http://", "https://")):
            st = _os.stat(path)
            return f"{_os.path.abspath(path)}:{st.st_size}:{int(st.st_mtime)}"
    except Exception:
        pass
    blob = data if isinstance(data, (bytes, bytearray)) else str(data).encode()
    return f"bytes:{len(blob)}:{hash(blob)}"


def _card_hint_line(cmd: str, exit_info=None) -> str:
    """卡片下方的可点击指令提示行（与按钮同源，保证每张卡片都有蓝字）。

    v7.0：忙碌状态下把「结束状态」指令排在最前面，点蓝字即可收尾。
    """
    labels = list(_command_actions(cmd))
    if exit_info and exit_info.get("actions"):
        labels = list(exit_info["actions"]) + [x for x in labels if x not in exit_info["actions"]]
    labels = labels[:4]
    return _linkify_commands(" · ".join(f"/{label}" for label in labels))


async def _send_image(raw, path, cmd: str = "", first: bool = True):
    """发送图片卡片。

    ElainaBot 文档 5.11：`sender.upload_media_image()` 可把图片上传为 QQ 素材并拿到
    `qqbot-media://` 引用，再以 `msg_type=2` 的 **Markdown** 消息发出。
    这样图片卡片也能同时带上 @触发者、可点击指令和快捷按钮
    （富媒体消息 msg_type=7 不支持 markdown / 键盘，所以优先走这条路）。
    上传失败或纯文本模式时回退到普通 reply_image。
    """
    try:
        if isinstance(path, (bytes, bytearray, memoryview)):
            data = bytes(path)
        elif isinstance(path, str) and path.startswith(("http://", "https://")):
            data = path
        else:
            with open(path, "rb") as f:
                data = f.read()
    except Exception as e:
        _logger.warning(f"【修仙插件】卡片读取失败: {e}")
        return

    appid = getattr(raw, "appid", None)
    if _use_markdown(appid):
        try:
            sender = getattr(raw, "sender", None)
            upload = getattr(sender, "upload_media_image", None)
            if upload is not None:
                # 同一张卡片复用已上传素材（平台素材 90 天有效，最多 100 张自动清理）
                cache_key = _card_cache_key(path, data)
                url = _CARD_MEDIA_CACHE.get(cache_key)
                if not url:
                    uploaded = await upload(data, file_name="xiuxian_card.png", return_error=True)
                    if isinstance(uploaded, tuple) and len(uploaded) == 2:
                        image, error = uploaded
                    else:                      # 兼容不支持 return_error 的适配器
                        image, error = uploaded, None
                    if image and image.get("url"):
                        url = image["url"]
                        if len(_CARD_MEDIA_CACHE) > 200:
                            _CARD_MEDIA_CACHE.clear()
                        _CARD_MEDIA_CACHE[cache_key] = url
                    elif error:
                        _logger.warning(f"【修仙插件】卡片素材上传失败，回退富媒体: {error}")
                if url:
                    exit_info = await _state_exit_info(raw) if first else None
                    buttons = None
                    if first:
                        buttons = _prepend_state_exit_row(
                            _state_actions.exit_row_from_info(exit_info),
                            _command_buttons(cmd))
                    parts = []
                    if first:
                        prefix = _mention_prefix(raw)
                        if prefix:
                            parts.append(prefix)
                    parts.append(f"![修仙卡片]({url})")
                    # 卡片里的指令在 Markdown 图片下方再给一份可点击蓝字，方便直接点
                    hint = _card_hint_line(cmd, exit_info)
                    if hint:
                        parts.append(hint)
                    try:
                        await raw.reply("\n".join(parts), msg_type=2, buttons=buttons)
                    except Exception:
                        await raw.reply("\n".join(parts), msg_type=2)
                    return
        except Exception as e:
            _logger.warning(f"【修仙插件】Markdown 卡片发送失败，回退富媒体: {e}")

    try:
        await raw.reply_image(data, "修仙面板")
    except Exception as e:
        _logger.warning(f"【修仙插件】图片发送失败: {e}")


def _make_command(plugin, cmd, desc, func):
    @handler(_build_pattern(cmd), name=cmd, desc=desc, ignore_at_check=True)
    async def _cmd(event, match):
        shim = _ShimEvent(event)
        shim._cmd = cmd          # 供回复增强（快捷按钮 / 可点击指令）识别来源指令
        _cmd_token = _CURRENT_CMD.set(cmd)   # 供卡片渲染等深层逻辑识别来源指令
        # 回填当前 AppID，供定时任务/广播定位机器人
        try:
            from .compat.api.star import set_current_appid
            set_current_appid(getattr(event, "appid", None))
        except Exception:
            pass
        remaining = match.group(1) if match and match.groups() else ""
        has_mention = bool(getattr(event, "mentions", None))
        kwargs = _parse_command_args(func, remaining, mention_offset=has_mention)

        # v7.5 灵石守卫：指令执行前后各取一次全服灵石快照，异常骤降就回滚 + 告警
        guard = None
        try:
            guard = _GoldGuard(_plugin.db, _plugin.config, cmd)
            if guard.enabled():
                await guard.snapshot()
            else:
                guard = None
        except Exception:
            guard = None

        try:
            async for r in func(plugin, shim, **kwargs):
                await _send_result(shim, r)
        finally:
            _CURRENT_CMD.reset(_cmd_token)
            if guard is not None:
                try:
                    tripped, alert = await guard.check_and_guard()
                    if tripped and alert:
                        await _reply_text(event, alert, cmd, first=False)
                except Exception as e:
                    _logger.warning(f"【灵石守卫】检查异常（不影响指令结果）: {e}")

    return _cmd


# ---- 单例与生命周期 ----

_plugin = XiuXianPlugin(_ShimContext(), PluginConfig(_load_config()))


def _normalize_event_mentions(event):
    """规范化群消息里的 @ 提及（框架 before_event 管道钩子）。

    要解决的两件事：
      1. 框架 sanitize_content 的正则是 `<@!?[A-Za-z0-9]+>`，当 openid 含有 `-`/`_`
         时残留的 `<@!xxx>` 会让「^/指令」锚定匹配失败 → 表现为指令毫无反应；
      2. 个别适配器不给 mentions 项补 member_openid，只有通用 id，
         这里统一补齐，保证后续目标解析能拿到与 event.user_id 同一命名空间的 id。
    """
    try:
        content = getattr(event, "content", "") or ""
        if not content:
            return event
        cleaned = _strip_at_markers(content)
        if cleaned != content:
            event.content = cleaned
            if not getattr(event, "raw_content", ""):
                event.raw_content = cleaned
        mentions = getattr(event, "mentions", None)
        if isinstance(mentions, list):
            for mention in mentions:
                if isinstance(mention, dict) and not mention.get("member_openid"):
                    fallback = mention.get("id") or mention.get("user_openid")
                    if fallback:
                        mention["member_openid"] = fallback
    except Exception:
        pass
    return event


_XIUXIAN_HOOK_OWNER = "xiuxian-promax-elaina"


def _init_reply_customizer():
    """初始化回复文案自定义引擎：数据目录 + 已知物品名（用于自动切占位）。"""
    try:
        _reply_customizer.db = _plugin.db
        _reply_customizer.set_data_dir(
            getattr(_PLUGIN_CTX, "data_dir", None) if _PLUGIN_CTX else None)
        try:
            _reply_customizer.set_known_names([c["name"] for c in _build_item_catalog()])
        except Exception:
            pass
        _reply_customizer.load()
        _logger.info(f"【修仙插件】回复文案自定义已加载：{len(_reply_customizer._overrides)} 条指令有自定义")
    except Exception as e:
        _logger.warning(f"【修仙插件】回复自定义初始化失败（将保持默认文案）: {e}")


def _register_event_hooks():
    try:
        from core.module.hook import get_hook_manager

        get_hook_manager().register("before_event", _normalize_event_mentions,
                                    owner=_XIUXIAN_HOOK_OWNER, priority=50)
    except Exception as e:  # pragma: no cover
        _logger.warning(f"【修仙插件】before_event 钩子注册失败（@ 清洗将回退框架默认行为）: {e}")


def _unregister_event_hooks():
    try:
        from core.module.hook import get_hook_manager

        get_hook_manager().unregister_owner(_XIUXIAN_HOOK_OWNER)
    except Exception:
        pass


@on_load
async def _xiuxian_on_load():
    await _plugin.initialize()
    _register_event_hooks()
    _init_reply_customizer()


@on_unload
async def _xiuxian_on_unload():
    await _plugin.terminate()
    try:
        _unregister_event_hooks()
        _unregister_config_page()
        _unregister_players_page()
        from core.plugin.web_pages import unregister_page as _unreg
        _unreg(_REPLIES_PAGE_KEY)
        _unreg(_SECTS_PAGE_KEY)
        _unreg(_TABLES_PAGE_KEY)
    except Exception:
        pass


# =====================================================================
# Web 配置页（ElainaBot 原生面板扩展）
#   页面：/api/web-pages/xiuxian-config（侧栏「模拟修仙」）
#   接口：GET/POST /api/ext/xiuxian/config
# 说明：插件必须在导入期间注册页面与路由，框架据此记录归属并随卸载自动清理路由。
# =====================================================================

_CONF_PAGE_KEY = "xiuxian-config"


def _config_page_path() -> str:
    return str(Path(__file__).parent / "resources" / "config_panel.html")


def _register_config_page():
    try:
        from core.plugin.web_pages import register_page

        register_page(
            _CONF_PAGE_KEY,
            "模拟修仙",
            source="plugin",
            source_name=_PLUGIN_CTX.name if _PLUGIN_CTX else "",
            html_file=_config_page_path(),
            icon="settings",
        )
    except Exception as e:  # pragma: no cover
        _logger.warning(f"【修仙插件】配置页注册失败（不影响游戏功能）: {e}")


def _unregister_config_page():
    from core.plugin.web_pages import unregister_page

    unregister_page(_CONF_PAGE_KEY)


_register_config_page()

try:
    from core.plugin.web_pages import register_route

    @register_route("GET", "/api/ext/xiuxian/config")
    async def _conf_api_get(request):
        """返回 schema 与当前配置值，供配置页渲染。"""
        from aiohttp import web as _web

        try:
            values = _load_config()
        except Exception as e:  # pragma: no cover
            return _web.json_response({"success": False, "message": f"读取配置失败: {e}"}, status=500)
        return _web.json_response(
            {
                "success": True,
                "plugin": _PLUGIN_CTX.name if _PLUGIN_CTX else "",
                "schema": load_conf_schema(),
                "values": values,
            }
        )

    @register_route("POST", "/api/ext/xiuxian/config")
    async def _conf_api_save(request):
        """保存配置页提交的值（按 schema 归一化后写入 data/config.yaml）。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        values = body.get("values")
        if not isinstance(values, dict):
            return _web.json_response({"success": False, "message": "缺少 values 字段"}, status=400)
        try:
            saved = save_config(values)
        except Exception as e:
            return _web.json_response({"success": False, "message": f"保存失败: {e}"}, status=500)
        _logger.info("【修仙插件】配置已通过 Web 面板更新，重载后生效")
        return _web.json_response({"success": True, "values": saved, "message": "已写入 data/config.yaml"})
except Exception as e:  # pragma: no cover
    _logger.warning(f"【修仙插件】配置页接口注册失败（不影响游戏功能）: {e}")


# =====================================================================
# Web 玩家管理面板（管理员）
#   页面：侧栏「修仙 · 玩家管理」
#   接口：全部挂在 /api/ext/xiuxian/ 下，默认复用面板登录鉴权
#   能力：查看全部玩家、分页搜索排序筛选、查看全部字段、改字段、发钱发修为、
#         设境界、改名、发称号、封禁解封、清冷却/重置状态、删除角色
# =====================================================================

_PLAYERS_PAGE_KEY = "xiuxian-players"

# 允许通过面板直接改写的列（白名单，其余列一律拒绝）
_EDITABLE_PLAYER_FIELDS = {
    "user_name", "level_index", "cultivation_type", "experience", "gold", "hp", "mp", "atk",
    "atkpractice", "sect_id", "sect_position", "sect_contribution", "spiritual_root", "lifespan",
    "state", "spiritual_qi", "max_spiritual_qi", "blood_qi", "max_blood_qi", "magic_damage",
    "physical_damage", "magic_defense", "physical_defense", "mental_power", "weapon", "armor",
    "main_technique", "title", "karma", "life_skill", "virtue_points", "fate_points",
    "reincarnation_count", "has_resurrection_pill", "has_debuff_shield",
}
# 数值列（支持 + / - 增减模式）
_NUMERIC_PLAYER_FIELDS = {
    "level_index", "experience", "gold", "hp", "mp", "atk", "atkpractice", "sect_id",
    "sect_position", "sect_contribution", "lifespan", "spiritual_qi", "max_spiritual_qi",
    "blood_qi", "max_blood_qi", "magic_damage", "physical_damage", "magic_defense",
    "physical_defense", "mental_power", "karma", "virtue_points", "fate_points",
    "reincarnation_count", "has_resurrection_pill", "has_debuff_shield",
}

# 列表页展示的简要字段（其余字段在详情里看）
_PLAYER_LIST_COLUMNS = [
    "user_id", "user_name", "level_index", "cultivation_type", "experience", "gold",
    "state", "sect_id", "sect_contribution", "karma", "reincarnation_count", "title",
]
# 支持的排序字段（防注入白名单）
_PLAYER_SORT_FIELDS = {
    "level_index", "experience", "gold", "sect_contribution", "karma", "reincarnation_count",
    "user_name", "user_id",
}


def _players_page_path() -> str:
    return str(Path(__file__).parent / "resources" / "players_panel.html")


def _coerce_card_value(value):
    """通用表写入时的宽松类型转换：空串→None，数字串→int/float。"""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"-?\d+", text):
            return int(text)
        if re.fullmatch(r"-?\d+\.\d+", text):
            return float(text)
        return value
    return value


_SECTS_PAGE_KEY = "xiuxian-sects"
_TABLES_PAGE_KEY = "xiuxian-tables"


def _register_extra_pages():
    """宗门管理 + 数据表 两个管理页。"""
    try:
        from core.plugin.web_pages import register_page

        base = Path(__file__).parent / "resources"
        register_page(_SECTS_PAGE_KEY, "修仙 · 宗门管理", source="plugin",
                      source_name=_PLUGIN_CTX.name if _PLUGIN_CTX else "",
                      html_file=str(base / "sects_panel.html"), icon="users-2")
        register_page(_TABLES_PAGE_KEY, "修仙 · 数据表", source="plugin",
                      source_name=_PLUGIN_CTX.name if _PLUGIN_CTX else "",
                      html_file=str(base / "tables_panel.html"), icon="database")
    except Exception as e:  # pragma: no cover
        _logger.warning(f"【修仙插件】管理页注册失败: {e}")


_REPLIES_PAGE_KEY = "xiuxian-replies"


def _replies_page_path() -> str:
    return str(Path(__file__).parent / "resources" / "replies_panel.html")


def _register_replies_page():
    try:
        from core.plugin.web_pages import register_page

        register_page(
            _REPLIES_PAGE_KEY,
            "修仙 · 回复文案",
            source="plugin",
            source_name=_PLUGIN_CTX.name if _PLUGIN_CTX else "",
            html_file=_replies_page_path(),
            icon="message-square",
        )
    except Exception as e:  # pragma: no cover
        _logger.warning(f"【修仙插件】回复文案页注册失败: {e}")


def _register_players_page():
    try:
        from core.plugin.web_pages import register_page

        register_page(
            _PLAYERS_PAGE_KEY,
            "修仙 · 玩家管理",
            source="plugin",
            source_name=_PLUGIN_CTX.name if _PLUGIN_CTX else "",
            html_file=_players_page_path(),
            icon="users",
        )
    except Exception as e:  # pragma: no cover
        _logger.warning(f"【修仙插件】玩家管理页注册失败: {e}")


def _unregister_players_page():
    from core.plugin.web_pages import unregister_page

    unregister_page(_PLAYERS_PAGE_KEY)


_register_players_page()
_register_replies_page()
_register_extra_pages()


async def _player_columns() -> list:
    async with _plugin.db.conn.execute("PRAGMA table_info(players)") as cur:
        rows = await cur.fetchall()
    return [r[1] for r in rows]


async def _fetch_player_row(uid: str):
    cols = await _player_columns()
    if not cols:
        return None
    sql = f"SELECT {', '.join(cols)} FROM players WHERE user_id = ?"
    async with _plugin.db.conn.execute(sql, (uid,)) as cur:
        row = await cur.fetchone()
    if not row:
        return None
    return dict(zip(cols, row))


async def _is_banned(uid: str) -> bool:
    try:
        return (await _plugin.db.ext.get_system_config(f"admin_ban_{uid}")) == "1"
    except Exception:
        return False


async def _set_banned(uid: str, banned: bool) -> None:
    await _plugin.db.ext.set_system_config(f"admin_ban_{uid}", "1" if banned else "")


from .handlers.utils import (
    validate_dao_name as _validate_dao_name,
    resolve_target_id,
    strip_at_markers as _strip_at_markers,
)
from .managers.reply_customizer import (
    CURRENT_CMD as _CURRENT_CMD,
    PLACEHOLDER,
    customizer as _reply_customizer,
)

try:
    from core.plugin.web_pages import register_route as _register_admin_route

    @_register_admin_route("GET", "/api/ext/xiuxian/players")
    async def _api_players(request):
        """玩家列表：分页 + 搜索 + 排序 + 筛选。"""
        from aiohttp import web as _web

        try:
            page = max(1, int(request.query.get("page", 1)))
        except ValueError:
            page = 1
        try:
            size = min(200, max(10, int(request.query.get("size", 50))))
        except ValueError:
            size = 50
        q = (request.query.get("q") or "").strip()
        sort = request.query.get("sort") or "level_index"
        if sort not in _PLAYER_SORT_FIELDS:
            sort = "level_index"
        order = "ASC" if (request.query.get("order") or "desc").lower() == "asc" else "DESC"
        state = (request.query.get("state") or "").strip()
        banned_filter = (request.query.get("banned") or "").strip()

        where, params = [], []
        if q:
            where.append("(user_name LIKE ? OR user_id LIKE ?)")
            params += [f"%{q}%", f"%{q}%"]
        if state:
            where.append("state = ?")
            params.append(state)
        where_sql = ("WHERE " + " AND ".join(where)) if where else ""

        cols = await _player_columns()
        select_cols = ", ".join(c for c in _PLAYER_LIST_COLUMNS if c in cols)
        async with _plugin.db.conn.execute(f"SELECT COUNT(*) FROM players {where_sql}", params) as cur:
            total = (await cur.fetchone())[0]
        offset = (page - 1) * size
        sql = (f"SELECT {select_cols} FROM players {where_sql} "
               f"ORDER BY {sort} {order} LIMIT ? OFFSET ?")
        async with _plugin.db.conn.execute(sql, params + [size, offset]) as cur:
            rows = await cur.fetchall()
        items = []
        for row in rows:
            item = dict(zip(_PLAYER_LIST_COLUMNS[:len(row)], row))
            item["banned"] = await _is_banned(str(item.get("user_id") or ""))
            items.append(item)
        if banned_filter in ("1", "0"):
            want = banned_filter == "1"
            items = [i for i in items if i["banned"] is want]

        return _web.json_response({
            "success": True, "total": total, "page": page, "size": size,
            "pages": max(1, (total + size - 1) // size), "items": items,
        })

    @_register_admin_route("GET", "/api/ext/xiuxian/overview")
    async def _api_overview(request):
        """全服概览：人数、经济、状态分布。"""
        from aiohttp import web as _web

        db = _plugin.db
        async with db.conn.execute(
            "SELECT COUNT(*), SUM(gold), SUM(experience), MAX(level_index) FROM players"
        ) as cur:
            count, gold_sum, exp_sum, max_level = await cur.fetchone()
        async with db.conn.execute(
            "SELECT state, COUNT(*) FROM players GROUP BY state ORDER BY COUNT(*) DESC"
        ) as cur:
            states = [{"state": r[0] or "未知", "count": r[1]} for r in await cur.fetchall()]
        async with db.conn.execute(
            "SELECT cultivation_type, COUNT(*) FROM players GROUP BY cultivation_type ORDER BY COUNT(*) DESC"
        ) as cur:
            jobs = [{"type": r[0] or "未知", "count": r[1]} for r in await cur.fetchall()]
        async with db.conn.execute(
            "SELECT COUNT(*) FROM players WHERE last_check_in_date = date('now','localtime')"
        ) as cur:
            today_checkin = (await cur.fetchone())[0]
        level_data = _plugin.config_manager.get_level_data("灵修")
        return _web.json_response({
            "success": True,
            "count": count or 0,
            "gold_sum": gold_sum or 0,
            "exp_sum": exp_sum or 0,
            "max_level": max_level or 0,
            "max_level_name": level_data[min(len(level_data) - 1, max_level or 0)]["level_name"] if level_data else "",
            "states": states,
            "jobs": jobs,
            "today_checkin": today_checkin or 0,
        })

    @_register_admin_route("GET", "/api/ext/xiuxian/player")
    async def _api_player_detail(request):
        """单个玩家全部字段 + 封禁状态。"""
        from aiohttp import web as _web

        uid = (request.query.get("uid") or "").strip()
        if not uid:
            return _web.json_response({"success": False, "message": "缺少 uid"}, status=400)
        row = await _fetch_player_row(uid)
        if not row:
            return _web.json_response({"success": False, "message": "玩家不存在"}, status=404)
        row["banned"] = await _is_banned(uid)
        try:
            row["level_name"] = _plugin.config_manager.get_level_data(
                row.get("cultivation_type") or "灵修"
            )[int(row.get("level_index") or 0)]["level_name"]
        except Exception:
            row["level_name"] = ""
        return _web.json_response({"success": True, "player": row})

    @_register_admin_route("POST", "/api/ext/xiuxian/player/update")
    async def _api_player_update(request):
        """修改玩家字段：mode = set（默认）/ add（数值增减）。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        uid = str(body.get("uid") or "").strip()
        fields = body.get("fields") or {}
        mode = (body.get("mode") or "set").lower()
        if not uid or not isinstance(fields, dict) or not fields:
            return _web.json_response({"success": False, "message": "缺少 uid 或 fields"}, status=400)

        row = await _fetch_player_row(uid)
        if not row:
            return _web.json_response({"success": False, "message": "玩家不存在"}, status=404)

        sets, params, applied = [], [], []
        for key, value in fields.items():
            if key not in _EDITABLE_PLAYER_FIELDS:
                return _web.json_response({"success": False, "message": f"字段不可修改: {key}"}, status=400)
            if key in _NUMERIC_PLAYER_FIELDS:
                try:
                    num = int(value)
                except (TypeError, ValueError):
                    return _web.json_response({"success": False, "message": f"{key} 需要整数"}, status=400)
                if mode == "add":
                    sets.append(f"{key} = MAX(0, COALESCE({key},0) + ?)")
                    params.append(num)
                else:
                    sets.append(f"{key} = ?")
                    params.append(max(0, num))
            else:
                if key == "user_name":
                    text = str(value).strip()
                    ok, err = _validate_dao_name(text)
                    if not ok:
                        return _web.json_response({"success": False, "message": err}, status=400)
                    exist = await _plugin.db.get_player_by_name(text)
                    if exist and exist.user_id != uid:
                        return _web.json_response(
                            {"success": False, "message": f"道号『{text}』已被占用"}, status=409)
                    value = text
                sets.append(f"{key} = ?")
                params.append(str(value))
            applied.append(key)

        sql = f"UPDATE players SET {', '.join(sets)} WHERE user_id = ?"
        await _plugin.db.conn.execute(sql, params + [uid])
        await _plugin.db.conn.commit()
        _logger.info(f"【修仙插件】管理面板修改玩家 {uid}: {applied} (mode={mode})")
        return _web.json_response({"success": True, "applied": applied,
                                   "player": await _fetch_player_row(uid)})

    # ---------- 资产：物品 / 丹药 / 功法 / 装备 / 侧表 ----------

    _ITEM_CATALOG_CACHE = {"data": None}

    def _build_item_catalog():
        """汇总配置里的全部可获取物品（名称 + 类型 + 阶位 + 参考价），供面板自动补全。"""
        if _ITEM_CATALOG_CACHE["data"] is not None:
            return _ITEM_CATALOG_CACHE["data"]
        catalog, seen = [], set()

        def _add(name, category, rank="", price=0, desc=""):
            name = str(name or "").strip()
            if not name or name in seen:
                return
            seen.add(name)
            catalog.append({"name": name, "type": category, "rank": rank,
                            "price": int(price or 0), "desc": str(desc or "")[:60]})

        base = Path(__file__).parent / "config"
        for fname, category in (("items.json", ""), ("weapons.json", "武器"),
                                ("techniques.json", "功法"), ("pills.json", "丹药"),
                                ("utility_pills.json", "丹药"), ("exp_pills.json", "丹药")):
            try:
                data = json.loads((base / fname).read_text(encoding="utf-8"))
            except Exception:
                continue
            entries = data.values() if isinstance(data, dict) else data
            for entry in entries:
                if isinstance(entry, dict) and entry.get("name"):
                    _add(entry["name"], entry.get("type") or category or "物品",
                         entry.get("rank", ""), entry.get("price", 0), entry.get("description", ""))
        _ITEM_CATALOG_CACHE["data"] = catalog
        return catalog

    def _parse_json_col(raw):
        try:
            value = json.loads(raw) if raw else {}
        except Exception:
            value = {}
        return value if isinstance(value, dict) else {}

    async def _player_row_min(uid: str):
        row = await _fetch_player_row(uid)
        return row

    @_register_admin_route("GET", "/api/ext/xiuxian/catalog")
    async def _api_catalog(request):
        """物品目录：供面板下拉补全（支持关键字过滤）。"""
        from aiohttp import web as _web

        q = (request.query.get("q") or "").strip().lower()
        limit = min(2000, int(request.query.get("limit") or 500))
        catalog = _build_item_catalog()
        if q:
            catalog = [c for c in catalog if q in c["name"].lower() or q in c["type"].lower()]
        return _web.json_response({"success": True, "total": len(catalog), "items": catalog[:limit]})

    @_register_admin_route("GET", "/api/ext/xiuxian/player/assets")
    async def _api_player_assets(request):
        """玩家全部持有物：储物戒 / 丹药 / 功法 / 装备 / 灵兽 / 灵田 / 洞天 / 银行 / 师徒 / 道侣。"""
        from aiohttp import web as _web

        uid = (request.query.get("uid") or "").strip()
        row = await _player_row_min(uid) if uid else None
        if not row:
            return _web.json_response({"success": False, "message": "玩家不存在"}, status=404)
        db = _plugin.db

        async def _rows(sql, params=()):
            try:
                async with db.conn.execute(sql, params) as cur:
                    rows = await cur.fetchall()
                    cols = [d[0] for d in cur.description] if cur.description else []
                return [dict(zip(cols, r)) for r in rows]
            except Exception:
                return []

        return _web.json_response({
            "success": True,
            "uid": uid,
            "name": row.get("user_name") or "无名道友",
            "storage": _parse_json_col(row.get("storage_ring_items")),
            "pills": _parse_json_col(row.get("pills_inventory")),
            "techniques": _parse_json_col(row.get("techniques")),
            "active_pill_effects": _parse_json_col(row.get("active_pill_effects")),
            "permanent_bonus": _parse_json_col(row.get("permanent_bonus")),
            "equipped": {
                "weapon": row.get("weapon") or "",
                "armor": row.get("armor") or "",
                "main_technique": row.get("main_technique") or "",
                "title": row.get("title") or "",
                "life_skill": row.get("life_skill") or "",
                "storage_ring": row.get("storage_ring") or "",
            },
            "pets": await _rows("SELECT * FROM player_pets WHERE user_id = ?", (uid,)),
            "farm": (await _rows("SELECT * FROM spirit_farms WHERE user_id = ?", (uid,)) or [None])[0],
            "land": (await _rows("SELECT * FROM blessed_lands WHERE user_id = ?", (uid,)) or [None])[0],
            "bank": (await _rows("SELECT * FROM bank_accounts WHERE user_id = ?", (uid,)) or [None])[0],
            "loans": await _rows("SELECT * FROM bank_loans WHERE user_id = ? AND repaid = 0", (uid,)),
            "partner": (await _rows("SELECT * FROM npc_partners WHERE user_id = ?", (uid,)) or [None])[0],
            "masters": await _rows("SELECT * FROM master_relations WHERE master_id = ? OR disciple_id = ?", (uid, uid)),
            "gifts": await _rows("SELECT * FROM pending_gifts WHERE receiver_id = ? OR sender_id = ?", (uid, uid)),
        })

    @_register_admin_route("POST", "/api/ext/xiuxian/player/item")
    async def _api_player_item(request):
        """增加 / 设置 / 删除 储物戒物品或丹药背包物品。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        uid = str(body.get("uid") or "").strip()
        bag = (body.get("bag") or "storage").lower()
        action = (body.get("action") or "add").lower()
        name = str(body.get("name") or "").strip()
        try:
            count = int(body.get("count") or 1)
        except (TypeError, ValueError):
            count = 1
        if bag not in ("storage", "pills"):
            return _web.json_response({"success": False, "message": "bag 只能是 storage / pills"}, status=400)
        if action not in ("add", "set", "remove"):
            return _web.json_response({"success": False, "message": "action 只能是 add / set / remove"}, status=400)
        if not name:
            return _web.json_response({"success": False, "message": "缺少物品名"}, status=400)
        row = await _player_row_min(uid)
        if not row:
            return _web.json_response({"success": False, "message": "玩家不存在"}, status=404)

        column = "storage_ring_items" if bag == "storage" else "pills_inventory"
        items = _parse_json_col(row.get(column))
        if action == "remove":
            items.pop(name, None)
        else:
            value = count if action == "set" else int(items.get(name, 0)) + count
            if value <= 0:
                items.pop(name, None)
            else:
                items[name] = value
        await _plugin.db.conn.execute(
            f"UPDATE players SET {column} = ? WHERE user_id = ?",
            (json.dumps(items, ensure_ascii=False), uid))
        await _plugin.db.conn.commit()
        _logger.info(f"【修仙插件】面板调整 {uid} 的{'储物戒' if bag == 'storage' else '丹药背包'}: {name} {action}")
        return _web.json_response({"success": True, "bag": bag, "items": items})

    @_register_admin_route("POST", "/api/ext/xiuxian/player/equip")
    async def _api_player_equip(request):
        """装备/心法/功法/称号/生活职业/储物戒 的设置与清空。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        uid = str(body.get("uid") or "").strip()
        slot = (body.get("slot") or "").strip()
        value = str(body.get("value") or "").strip()
        allowed = {"weapon", "armor", "main_technique", "title", "life_skill", "storage_ring"}
        if slot not in allowed:
            return _web.json_response({"success": False, "message": f"slot 只能是 {'/'.join(sorted(allowed))}"}, status=400)
        if not await _player_row_min(uid):
            return _web.json_response({"success": False, "message": "玩家不存在"}, status=404)
        await _plugin.db.conn.execute(
            f"UPDATE players SET {slot} = ? WHERE user_id = ?", (value, uid))
        await _plugin.db.conn.commit()
        return _web.json_response({"success": True, "slot": slot, "value": value})

    @_register_admin_route("POST", "/api/ext/xiuxian/player/json")
    async def _api_player_json(request):
        """直接改写 JSON 列（永久加成 / 功法表 / 丹药效果等），带 JSON 校验。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        uid = str(body.get("uid") or "").strip()
        field = (body.get("field") or "").strip()
        allowed = {"permanent_bonus", "techniques", "permanent_pill_gains", "active_pill_effects",
                   "daily_pill_usage", "storage_ring_items", "pills_inventory"}
        if field not in allowed:
            return _web.json_response({"success": False, "message": f"字段不可直接改写: {field}"}, status=400)
        if not await _player_row_min(uid):
            return _web.json_response({"success": False, "message": "玩家不存在"}, status=404)
        value = body.get("value")
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except Exception as e:
                return _web.json_response({"success": False, "message": f"JSON 解析失败: {e}"}, status=400)
        if not isinstance(value, (dict, list)):
            return _web.json_response({"success": False, "message": "值必须是对象或数组"}, status=400)
        await _plugin.db.conn.execute(
            f"UPDATE players SET {field} = ? WHERE user_id = ?",
            (json.dumps(value, ensure_ascii=False), uid))
        await _plugin.db.conn.commit()
        return _web.json_response({"success": True, "field": field, "value": value})

    # 侧表（灵兽/灵田/洞天/银行）允许编辑的列
    _SIDE_TABLES = {
        "player_pets": {"pet_name", "pet_type", "level", "exp"},
        "spirit_farms": {"level", "crops", "fertility"},
        "blessed_lands": {"land_type", "land_name", "level", "exp_bonus", "gold_per_hour", "furniture"},
        "bank_accounts": {"balance", "last_interest_time"},
    }

    @_register_admin_route("POST", "/api/ext/xiuxian/player/table")
    async def _api_player_table(request):
        """灵兽 / 灵田 / 洞天 / 银行 的插入、修改、删除。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        uid = str(body.get("uid") or "").strip()
        table = (body.get("table") or "").strip()
        action = (body.get("action") or "update").lower()
        fields = body.get("fields") or {}
        row_id = body.get("id")
        if table not in _SIDE_TABLES:
            return _web.json_response({"success": False, "message": f"表不可编辑: {table}"}, status=400)
        allowed = _SIDE_TABLES[table]
        if not isinstance(fields, dict):
            return _web.json_response({"success": False, "message": "fields 必须是对象"}, status=400)
        fields = {k: v for k, v in fields.items() if k in allowed}
        if not await _player_row_min(uid):
            return _web.json_response({"success": False, "message": "玩家不存在"}, status=404)

        db = _plugin.db
        if action == "delete":
            if row_id is None and table != "bank_accounts":
                return _web.json_response({"success": False, "message": "缺少 id"}, status=400)
            if table == "bank_accounts":
                await db.conn.execute("DELETE FROM bank_accounts WHERE user_id = ?", (uid,))
            else:
                await db.conn.execute(f"DELETE FROM {table} WHERE id = ? AND user_id = ?", (row_id, uid))
            await db.conn.commit()
            return _web.json_response({"success": True, "message": "已删除"})

        if action == "insert" or (table in ("spirit_farms", "blessed_lands", "bank_accounts")
                                  and not await _table_has_row(table, uid)):
            if not fields:
                return _web.json_response({"success": False, "message": "缺少 fields"}, status=400)
            cols = ["user_id"] + list(fields.keys())
            placeholders = ", ".join("?" for _ in cols)
            await db.conn.execute(
                f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})",
                [uid] + list(fields.values()))
            await db.conn.commit()
            return _web.json_response({"success": True, "message": "已新增"})

        if not fields:
            return _web.json_response({"success": False, "message": "没有可改字段"}, status=400)
        sets = ", ".join(f"{k} = ?" for k in fields)
        if table in ("spirit_farms", "blessed_lands", "bank_accounts"):
            await db.conn.execute(f"UPDATE {table} SET {sets} WHERE user_id = ?",
                                  list(fields.values()) + [uid])
        else:
            if row_id is None:
                return _web.json_response({"success": False, "message": "缺少 id"}, status=400)
            await db.conn.execute(f"UPDATE {table} SET {sets} WHERE id = ? AND user_id = ?",
                                  list(fields.values()) + [row_id, uid])
        await db.conn.commit()
        return _web.json_response({"success": True, "message": "已更新"})

    async def _table_has_row(table: str, uid: str) -> bool:
        try:
            async with _plugin.db.conn.execute(f"SELECT 1 FROM {table} WHERE user_id = ? LIMIT 1", (uid,)) as cur:
                return bool(await cur.fetchone())
        except Exception:
            return False

    # ---------- 宗门管理 ----------

    _SECT_EDITABLE = {"sect_name", "sect_owner", "sect_scale", "sect_used_stone",
                      "sect_fairyland", "sect_materials", "mainbuff", "secbuff",
                      "elixir_room_level", "buildings"}

    async def _sect_owner_name(uid):
        try:
            player = await _plugin.db.get_player_by_id(str(uid or ""))
            if player:
                return (player.user_name or "无名道友"), player.user_id
        except Exception:
            pass
        return "无名道友", str(uid or "")

    def _json_safe(value):
        if isinstance(value, (bytes, bytearray)):
            return value.decode("utf-8", "ignore")
        return value

    @_register_admin_route("GET", "/api/ext/xiuxian/sects")
    async def _api_sects(request):
        """宗门列表：名称/宗主/规模/资金/成员数/建筑。"""
        from aiohttp import web as _web

        db = _plugin.db
        rows = []
        try:
            async with db.conn.execute(
                "SELECT s.sect_id, s.sect_name, s.sect_owner, s.sect_scale, s.sect_used_stone,"
                " s.sect_materials, s.sect_fairyland, s.elixir_room_level, s.buildings,"
                " (SELECT COUNT(*) FROM players p WHERE p.sect_id = s.sect_id) AS members,"
                " (SELECT COALESCE(SUM(p.sect_contribution),0) FROM players p WHERE p.sect_id = s.sect_id) AS contribution"
                " FROM sects s ORDER BY s.sect_id"
            ) as cur:
                rows = await cur.fetchall()
        except Exception as e:
            return _web.json_response({"success": False, "message": f"读取失败: {e}"}, status=500)

        items = []
        for r in rows:
            owner_name, owner_id = await _sect_owner_name(r[2])
            try:
                buildings = json.loads(r[8]) if r[8] else {}
            except Exception:
                buildings = {}
            items.append({
                "sect_id": r[0], "sect_name": r[1], "sect_owner": r[2],
                "owner_name": owner_name, "sect_scale": r[3], "sect_used_stone": r[4],
                "sect_materials": r[5], "sect_fairyland": r[6], "elixir_room_level": r[7],
                "buildings": buildings, "members": r[9], "contribution": r[10],
            })
        return _web.json_response({"success": True, "total": len(items), "items": items})

    @_register_admin_route("GET", "/api/ext/xiuxian/sect")
    async def _api_sect_detail(request):
        """宗门详情：全字段 + 成员列表。"""
        from aiohttp import web as _web

        try:
            sect_id = int(request.query.get("id") or 0)
        except ValueError:
            sect_id = 0
        if not sect_id:
            return _web.json_response({"success": False, "message": "缺少 id"}, status=400)
        db = _plugin.db
        async with db.conn.execute("SELECT * FROM sects WHERE sect_id = ?", (sect_id,)) as cur:
            row = await cur.fetchone()
            cols = [d[0] for d in cur.description] if cur.description else []
        if not row:
            return _web.json_response({"success": False, "message": "宗门不存在"}, status=404)
        sect = dict(zip(cols, [_json_safe(v) for v in row]))
        owner_name, _ = await _sect_owner_name(sect.get("sect_owner"))
        sect["owner_name"] = owner_name
        try:
            sect["buildings_obj"] = json.loads(sect.get("buildings") or "{}")
        except Exception:
            sect["buildings_obj"] = {}

        members = []
        try:
            async with db.conn.execute(
                "SELECT user_id, user_name, level_index, cultivation_type, sect_position,"
                " sect_contribution, gold, state FROM players WHERE sect_id = ?"
                " ORDER BY sect_position ASC, sect_contribution DESC", (sect_id,)
            ) as cur:
                mrows = await cur.fetchall()
                mcols = [d[0] for d in cur.description]
            members = [dict(zip(mcols, [_json_safe(v) for v in r])) for r in mrows]
        except Exception:
            pass
        return _web.json_response({"success": True, "sect": sect, "members": members,
                                   "columns": cols})

    @_register_admin_route("POST", "/api/ext/xiuxian/sect/update")
    async def _api_sect_update(request):
        """宗门字段修改（含宗主转移）。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        try:
            sect_id = int(body.get("sect_id") or 0)
        except (TypeError, ValueError):
            sect_id = 0
        fields = body.get("fields") or {}
        if not sect_id or not isinstance(fields, dict) or not fields:
            return _web.json_response({"success": False, "message": "缺少 sect_id 或 fields"}, status=400)

        db = _plugin.db
        async with db.conn.execute("SELECT sect_id FROM sects WHERE sect_id = ?", (sect_id,)) as cur:
            if not await cur.fetchone():
                return _web.json_response({"success": False, "message": "宗门不存在"}, status=404)

        sets, params, applied = [], [], []
        for key, value in fields.items():
            if key not in _SECT_EDITABLE:
                return _web.json_response({"success": False, "message": f"字段不可修改: {key}"}, status=400)
            if key == "sect_name":
                name = str(value).strip()
                if not (2 <= len(name) <= 16):
                    return _web.json_response({"success": False, "message": "宗门名需 2-16 字"}, status=400)
                async with db.conn.execute(
                    "SELECT sect_id FROM sects WHERE sect_name = ? AND sect_id != ?", (name, sect_id)
                ) as cur:
                    if await cur.fetchone():
                        return _web.json_response({"success": False, "message": "宗门名已存在"}, status=409)
                value = name
            elif key == "sect_owner":
                new_owner = str(value).strip()
                if not new_owner:
                    return _web.json_response({"success": False, "message": "宗主不能为空"}, status=400)
                player = await db.get_player_by_id(new_owner)
                if not player:
                    # 允许用道号指定
                    player = await db.get_player_by_name(new_owner)
                    if not player:
                        return _web.json_response({"success": False, "message": "找不到该玩家"}, status=404)
                    new_owner = player.user_id
                value = new_owner
                # 旧宗主降为普通成员
                owner_before = None
                async with db.conn.execute("SELECT sect_owner FROM sects WHERE sect_id = ?", (sect_id,)) as cur:
                    r = await cur.fetchone()
                    owner_before = r[0] if r else None
                if owner_before and owner_before != new_owner:
                    await db.conn.execute(
                        "UPDATE players SET sect_position = 4 WHERE user_id = ? AND sect_id = ?",
                        (owner_before, sect_id))
                # 新宗主入宗并设为主位
                await db.conn.execute(
                    "UPDATE players SET sect_id = ?, sect_position = 0 WHERE user_id = ?",
                    (sect_id, new_owner))
            elif key == "buildings":
                if isinstance(value, str):
                    try:
                        value = json.loads(value)
                    except Exception as e:
                        return _web.json_response({"success": False, "message": f"buildings JSON 错误: {e}"}, status=400)
                value = json.dumps(value, ensure_ascii=False)
            elif key in ("sect_scale", "sect_used_stone", "sect_materials", "sect_fairyland",
                         "elixir_room_level"):
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    return _web.json_response({"success": False, "message": f"{key} 需要整数"}, status=400)
            else:
                value = "" if value is None else str(value)
            sets.append(f"{key} = ?")
            params.append(value)
            applied.append(key)

        await db.conn.execute(f"UPDATE sects SET {', '.join(sets)} WHERE sect_id = ?", params + [sect_id])
        await db.conn.commit()
        _logger.info(f"【修仙插件】管理面板修改宗门 {sect_id}: {applied}")
        return _web.json_response({"success": True, "applied": applied})

    @_register_admin_route("POST", "/api/ext/xiuxian/sect/action")
    async def _api_sect_action(request):
        """宗门快捷操作：解散 / 踢成员 / 改职位 / 转移宗主 / 新建宗门 / 拉人入宗。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        action = (body.get("action") or "").strip()
        db = _plugin.db

        def _as_int(v):
            try:
                return int(v)
            except (TypeError, ValueError):
                return 0

        async def _resolve_uid(raw):
            """支持 user_id 或道号。"""
            raw = str(raw or "").strip()
            if not raw:
                return None
            p = await db.get_player_by_id(raw)
            if not p:
                p = await db.get_player_by_name(raw)
            return p

        if action == "disband":
            sect_id = _as_int(body.get("sect_id"))
            if not sect_id:
                return _web.json_response({"success": False, "message": "缺少 sect_id"}, status=400)
            await db.conn.execute("UPDATE players SET sect_id = 0, sect_position = 4 WHERE sect_id = ?", (sect_id,))
            await db.conn.execute("DELETE FROM sects WHERE sect_id = ?", (sect_id,))
            await db.conn.commit()
            return _web.json_response({"success": True, "message": "宗门已解散，成员全部转为散修"})

        if action == "kick":
            sect_id = _as_int(body.get("sect_id"))
            player = await _resolve_uid(body.get("uid"))
            if not sect_id or not player:
                return _web.json_response({"success": False, "message": "参数不完整"}, status=400)
            await db.conn.execute(
                "UPDATE players SET sect_id = 0, sect_position = 4 WHERE user_id = ? AND sect_id = ?",
                (player.user_id, sect_id))
            await db.conn.commit()
            return _web.json_response({"success": True, "message": f"已将【{player.user_name or player.user_id}】移出宗门"})

        if action == "join":
            sect_id = _as_int(body.get("sect_id"))
            player = await _resolve_uid(body.get("uid"))
            if not sect_id or not player:
                return _web.json_response({"success": False, "message": "参数不完整"}, status=400)
            position = _as_int(body.get("position") or 4)
            await db.conn.execute(
                "UPDATE players SET sect_id = ?, sect_position = ? WHERE user_id = ?",
                (sect_id, position, player.user_id))
            await db.conn.commit()
            return _web.json_response({"success": True, "message": f"已把【{player.user_name or player.user_id}】加入宗门"})

        if action == "set_position":
            sect_id = _as_int(body.get("sect_id"))
            player = await _resolve_uid(body.get("uid"))
            position = _as_int(body.get("position"))
            if not sect_id or not player or position < 0 or position > 4:
                return _web.json_response({"success": False, "message": "参数不完整（职位 0-4）"}, status=400)
            await db.conn.execute(
                "UPDATE players SET sect_position = ? WHERE user_id = ? AND sect_id = ?",
                (position, player.user_id, sect_id))
            await db.conn.commit()
            return _web.json_response({"success": True, "message": "职位已更新"})

        if action == "create":
            owner = await _resolve_uid(body.get("uid"))
            name = str(body.get("name") or "").strip()
            if not owner or not (2 <= len(name) <= 16):
                return _web.json_response({"success": False, "message": "需要玩家（uid/道号）与 2-16 字宗门名"}, status=400)
            try:
                from .data.database_extended import Sect  # noqa: F401  (兼容不同模型位置)
            except Exception:
                pass
            try:
                await db.conn.execute(
                    "INSERT INTO sects (sect_name, sect_owner, sect_scale, sect_used_stone,"
                    " sect_fairyland, sect_materials, mainbuff, secbuff, elixir_room_level, buildings)"
                    " VALUES (?,?,1,0,0,0,'','',1,'{}')", (name, owner.user_id))
                async with db.conn.execute("SELECT last_insert_rowid()") as cur:
                    sect_id = (await cur.fetchone())[0]
                await db.conn.execute(
                    "UPDATE players SET sect_id = ?, sect_position = 0 WHERE user_id = ?",
                    (sect_id, owner.user_id))
                await db.conn.commit()
                return _web.json_response({"success": True, "message": f"已创建宗门【{name}】(ID {sect_id})",
                                           "sect_id": sect_id})
            except Exception as e:
                return _web.json_response({"success": False, "message": f"创建失败: {e}"}, status=500)

        return _web.json_response({"success": False, "message": f"未知操作: {action}"}, status=400)

    # ---------- 通用数据表浏览（覆盖商店/秘境/Boss/悬赏/拍卖等所有表） ----------

    _TABLE_BLOCKLIST = {"sqlite_sequence", "sqlite_master"}

    async def _table_columns(name: str):
        async with _plugin.db.conn.execute(f"PRAGMA table_info({name})") as cur:
            rows = await cur.fetchall()
        return [{"name": r[1], "type": r[2] or "", "notnull": bool(r[3]), "pk": bool(r[5])} for r in rows]

    @_register_admin_route("GET", "/api/ext/xiuxian/tables")
    async def _api_tables(request):
        """所有数据表 + 行数。"""
        from aiohttp import web as _web

        items = []
        try:
            async with _plugin.db.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ) as cur:
                names = [r[0] for r in await cur.fetchall()]
            for name in names:
                if name in _TABLE_BLOCKLIST:
                    continue
                try:
                    async with _plugin.db.conn.execute(f"SELECT COUNT(*) FROM {name}") as cur:
                        count = (await cur.fetchone())[0]
                except Exception:
                    count = -1
                items.append({"name": name, "rows": count})
        except Exception as e:
            return _web.json_response({"success": False, "message": str(e)}, status=500)
        return _web.json_response({"success": True, "items": items})

    @_register_admin_route("GET", "/api/ext/xiuxian/table")
    async def _api_table_rows(request):
        """分页读取任意表。"""
        from aiohttp import web as _web

        name = (request.query.get("name") or "").strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name or "") or name in _TABLE_BLOCKLIST:
            return _web.json_response({"success": False, "message": "非法表名"}, status=400)
        try:
            page = max(1, int(request.query.get("page") or 1))
            size = min(500, max(10, int(request.query.get("size") or 50)))
        except ValueError:
            page, size = 1, 50
        cols = await _table_columns(name)
        if not cols:
            return _web.json_response({"success": False, "message": "表不存在"}, status=404)
        col_names = [c["name"] for c in cols]
        try:
            async with _plugin.db.conn.execute(f"SELECT COUNT(*) FROM {name}") as cur:
                total = (await cur.fetchone())[0]
            async with _plugin.db.conn.execute(
                f"SELECT * FROM {name} LIMIT ? OFFSET ?", (size, (page - 1) * size)
            ) as cur:
                rows = await cur.fetchall()
                rcols = [d[0] for d in cur.description]
        except Exception as e:
            return _web.json_response({"success": False, "message": str(e)}, status=500)
        items = [dict(zip(rcols, [_json_safe(v) for v in r])) for r in rows]
        return _web.json_response({"success": True, "name": name, "columns": cols,
                                   "total": total, "page": page, "size": size, "items": items})

    @_register_admin_route("POST", "/api/ext/xiuxian/table/write")
    async def _api_table_write(request):
        """通用写入：update / insert / delete（列名白名单来自 PRAGMA）。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        name = str(body.get("name") or "").strip()
        action = (body.get("action") or "update").lower()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name or "") or name in _TABLE_BLOCKLIST:
            return _web.json_response({"success": False, "message": "非法表名"}, status=400)
        cols = await _table_columns(name)
        valid = {c["name"] for c in cols}
        pk_cols = [c["name"] for c in cols if c["pk"]] or [cols[0]["name"] if cols else ""]
        fields = body.get("fields") or {}
        key = body.get("key") or {}
        if not isinstance(fields, dict) or not isinstance(key, dict):
            return _web.json_response({"success": False, "message": "fields/key 必须是对象"}, status=400)
        fields = {k: _coerce_card_value(v) for k, v in fields.items() if k in valid}
        key = {k: _coerce_card_value(v) for k, v in key.items() if k in valid}

        try:
            if action == "update":
                if not fields or not key:
                    return _web.json_response({"success": False, "message": "缺少 fields 或 key"}, status=400)
                sets = ", ".join(f"{k} = ?" for k in fields)
                where = " AND ".join(f"{k} = ?" for k in key)
                await _plugin.db.conn.execute(
                    f"UPDATE {name} SET {sets} WHERE {where}",
                    list(fields.values()) + list(key.values()))
            elif action == "insert":
                if not fields:
                    return _web.json_response({"success": False, "message": "缺少 fields"}, status=400)
                c = ", ".join(fields)
                ph = ", ".join("?" for _ in fields)
                await _plugin.db.conn.execute(f"INSERT INTO {name} ({c}) VALUES ({ph})",
                                              list(fields.values()))
            elif action == "delete":
                if not key:
                    return _web.json_response({"success": False, "message": "缺少 key"}, status=400)
                where = " AND ".join(f"{k} = ?" for k in key)
                await _plugin.db.conn.execute(f"DELETE FROM {name} WHERE {where}", list(key.values()))
            else:
                return _web.json_response({"success": False, "message": f"未知操作: {action}"}, status=400)
            await _plugin.db.conn.commit()
            return _web.json_response({"success": True, "message": "已写入", "pk": pk_cols})
        except Exception as e:
            return _web.json_response({"success": False, "message": f"写入失败: {e}"}, status=500)

    # ---------- 回复文案自定义 ----------

    @_register_admin_route("GET", "/api/ext/xiuxian/replies")
    async def _api_replies(request):
        """回复文案：按指令列采集到的结构（含自定义状态与编辑器要用的 token）。"""
        from aiohttp import web as _web

        cmd = (request.query.get("cmd") or "").strip()
        try:
            limit = min(1000, int(request.query.get("limit") or 500))
        except ValueError:
            limit = 500
        items = await _reply_customizer.list_samples(cmd or None, limit) if cmd else []
        summary = await _reply_customizer.summary()
        return _web.json_response({
            "success": True,
            "enabled": _reply_customizer.enabled,
            "placeholder": PLACEHOLDER,
            "stats": _reply_customizer.stats(),
            "summary": summary,
            "items": items,
        })

    @_register_admin_route("POST", "/api/ext/xiuxian/replies/save")
    async def _api_replies_save(request):
        """保存单条文案的自定义模板。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        cmd = str(body.get("cmd") or "").strip()
        fp = str(body.get("fp") or "").strip()
        tokens = body.get("tokens")
        if not cmd or not fp or not isinstance(tokens, list):
            return _web.json_response({"success": False, "message": "缺少 cmd / fp / tokens"}, status=400)
        ok, err = _reply_customizer.save_override(cmd, fp, tokens, anchors=body.get("anchors"),
                                                  sample=body.get("sample", ""))
        if not ok:
            return _web.json_response({"success": False, "message": err}, status=400)
        return _web.json_response({"success": True, "message": "已保存"})

    @_register_admin_route("POST", "/api/ext/xiuxian/replies/reset")
    async def _api_replies_reset(request):
        """恢复默认：全部 / 单指令 / 单结构。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            body = {}
        cmd = str(body.get("cmd") or "").strip() or None
        fp = str(body.get("fp") or "").strip() or None
        _reply_customizer.reset(cmd, fp)
        scope = "全部" if not cmd else (f"{cmd}/{fp}" if fp else cmd)
        return _web.json_response({"success": True, "message": f"已恢复默认：{scope}"})

    @_register_admin_route("POST", "/api/ext/xiuxian/replies/toggle")
    async def _api_replies_toggle(request):
        """全局开关：关闭后一律使用原始文案。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            body = {}
        _reply_customizer.set_enabled(bool(body.get("enabled", True)))
        return _web.json_response({"success": True, "enabled": _reply_customizer.enabled})

    @_register_admin_route("POST", "/api/ext/xiuxian/replies/clear_samples")
    async def _api_replies_clear(request):
        """清空采集数据（不影响已保存的自定义）。"""
        from aiohttp import web as _web

        try:
            await _plugin.db.conn.execute("DELETE FROM reply_samples")
            await _plugin.db.conn.commit()
        except Exception as e:
            return _web.json_response({"success": False, "message": f"清空失败: {e}"}, status=500)
        return _web.json_response({"success": True, "message": "采集数据已清空"})

    @_register_admin_route("GET", "/api/ext/xiuxian/replies/export")
    async def _api_replies_export(request):
        """导出全部自定义（JSON 下载）。"""
        from aiohttp import web as _web

        return _web.json_response({
            "version": 1,
            "enabled": _reply_customizer.enabled,
            "commands": _reply_customizer._overrides,
        }, dumps=lambda o: json.dumps(o, ensure_ascii=False, indent=1))

    @_register_admin_route("POST", "/api/ext/xiuxian/replies/import")
    async def _api_replies_import(request):
        """导入自定义（覆盖）。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        commands = body.get("commands") if isinstance(body, dict) else None
        if not isinstance(commands, dict):
            return _web.json_response({"success": False, "message": "缺少 commands 字段"}, status=400)
        _reply_customizer._overrides = commands
        if "enabled" in body:
            _reply_customizer._enabled = bool(body["enabled"])
        _reply_customizer.save()
        return _web.json_response({"success": True, "message": f"已导入 {len(commands)} 条指令的自定义"})

    @_register_admin_route("POST", "/api/ext/xiuxian/player/action")
    async def _api_player_action(request):
        """快捷操作：解卡/封禁/解封/改名/发称号/删除。"""
        from aiohttp import web as _web

        try:
            body = await request.json()
        except Exception:
            return _web.json_response({"success": False, "message": "请求体不是合法 JSON"}, status=400)
        uid = str(body.get("uid") or "").strip()
        action = (body.get("action") or "").strip()
        if not uid or not action:
            return _web.json_response({"success": False, "message": "缺少 uid 或 action"}, status=400)
        if not await _fetch_player_row(uid):
            return _web.json_response({"success": False, "message": "玩家不存在"}, status=404)

        db = _plugin.db
        if action == "unlock":
            try:
                await db.ext.set_user_busy(uid, 0, 0, extra_data={})
            except Exception:
                pass
            await db.conn.execute(
                "UPDATE players SET state='空闲', cultivation_start_time=0 WHERE user_id=?", (uid,))
            await db.conn.commit()
            return _web.json_response({"success": True, "message": "已重置为【空闲】"})
        if action == "ban":
            await _set_banned(uid, True)
            return _web.json_response({"success": True, "message": "已封禁"})
        if action == "unban":
            await _set_banned(uid, False)
            return _web.json_response({"success": True, "message": "已解封"})
        if action == "delete":
            await db.delete_player_cascade(uid)
            await _set_banned(uid, False)
            return _web.json_response({"success": True, "message": "角色已删除"})
        if action == "title":
            title = str(body.get("title") or "").strip()
            if not title:
                return _web.json_response({"success": False, "message": "缺少 title"}, status=400)
            await db.update_player_fields(uid, title=title)
            return _web.json_response({"success": True, "message": f"已发放称号【{title}】"})
        return _web.json_response({"success": False, "message": f"未知操作: {action}"}, status=400)

except Exception as e:  # pragma: no cover
    _logger.warning(f"【修仙插件】玩家管理接口注册失败: {e}")


# ---- 指令注册（import 阶段完成，供框架收集） ----

for _entry in _get_registry():
    _make_command(_plugin, _entry["cmd"], _entry["desc"], _entry["func"])

_logger.info(f"【修仙插件】已注册 {len(_get_registry())} 条指令到 ElainaBot")
