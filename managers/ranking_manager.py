# managers/ranking_manager.py
"""
排行榜系统管理器 - 处理各种排行榜逻辑
"""

from typing import Tuple, TYPE_CHECKING, Optional
from ..data.data_manager import DataBase
from ..managers.combat_manager import CombatManager

__all__ = ["RankingManager", "POSITION_MAP", "MAX_NAME_LENGTH"]

if TYPE_CHECKING:
    from ..config_manager import ConfigManager
    from ..models import Player

# 宗门职位映射（安全映射，防止索引越界）
POSITION_MAP = {
    0: "宗主",
    1: "长老",
    2: "亲传",
    3: "内门",
    4: "外门",
}

# 名称最大显示长度
MAX_NAME_LENGTH = 12


def _short_id(user_id) -> str:
    """安全获取短ID，防止非字符串类型报错"""
    if user_id is None:
        return "未知"
    return str(user_id)[:6]


def _safe_name(player: Optional["Player"], fallback_id) -> str:
    """安全获取玩家名称，带长度截断和特殊字符过滤"""
    if player and player.user_name:
        name = player.user_name
    else:
        name = "无名道友"
    
    # 过滤危险字符（@可能触发群通知）
    name = name.replace("@", "＠")
    # 截断过长名称
    if len(name) > MAX_NAME_LENGTH:
        name = name[:MAX_NAME_LENGTH] + "…"
    return name


class RankingManager:
    """排行榜系统管理器"""
    
    def __init__(self, db: DataBase, combat_mgr: CombatManager, config_manager: "ConfigManager"):
        self.db = db
        self.combat_mgr = combat_mgr
        self.config_manager = config_manager
        
        # 延迟导入，避免循环依赖，只初始化一次
        from ..core import EquipmentManager
        self.equipment_manager = EquipmentManager(self.db, self.config_manager)
    
    async def get_level_ranking(self, limit: int = 10) -> Tuple[bool, str]:
        """
        境界排行榜
        
        Args:
            limit: 显示数量
            
        Returns:
            (成功标志, 消息)
        """
        all_players = await self.db.get_all_players()
        
        if not all_players:
            return False, "❌ 暂无数据！"
        
        # 按修为排序
        sorted_players = sorted(all_players, key=lambda p: p.experience, reverse=True)[:limit]
        
        msg = "📊 境界排行榜\n"
        msg += "━━━━━━━━━━━━━━━\n"
        
        for idx, player in enumerate(sorted_players, 1):
            name = _safe_name(player, player.user_id)
            level_name = player.get_level(self.config_manager)
            msg += f"{idx}. {name}\n"
            msg += f"   境界：{level_name} | 修为：{player.experience:,}\n\n"
        
        return True, msg
    
    async def get_power_ranking(self, limit: int = 10) -> Tuple[bool, str]:
        """
        战力排行榜（基于综合属性）
        
        战力计算公式：物伤 + 法伤 + 物防 + 法防 + 精神力/10
        与玩家信息显示的战力保持一致
        
        Args:
            limit: 显示数量
            
        Returns:
            (成功标志, 消息)
        """
        all_players = await self.db.get_all_players()
        
        if not all_players:
            return False, "❌ 暂无数据！"
        
        # 计算战力（综合属性）
        player_power = []
        for player in all_players:
            # 获取装备加成
            equipped_items = self.equipment_manager.get_equipped_items(
                player,
                self.config_manager.items_data,
                self.config_manager.weapons_data
            )
            
            # 排行榜显示基础战力，不含临时丹药效果（更公平）
            total_attrs = player.get_total_attributes(equipped_items, None)
            
            # 战力 = 物伤 + 法伤 + 物防 + 法防 + 精神力/10
            combat_power = (
                int(total_attrs['physical_damage']) + int(total_attrs['magic_damage']) +
                int(total_attrs['physical_defense']) + int(total_attrs['magic_defense']) +
                int(total_attrs['mental_power']) // 10
            )
            player_power.append((player, combat_power, total_attrs))
        
        # 按战力排序
        sorted_players = sorted(player_power, key=lambda x: x[1], reverse=True)[:limit]
        
        msg = "📊 战力排行榜\n"
        msg += "━━━━━━━━━━━━━━━\n"
        
        for idx, (player, power, attrs) in enumerate(sorted_players, 1):
            name = _safe_name(player, player.user_id)
            # 显示主要攻击属性（根据修炼类型）
            if player.cultivation_type == "体修":
                main_atk = int(attrs['physical_damage'])
                atk_label = "物伤"
            else:
                main_atk = int(attrs['magic_damage'])
                atk_label = "法伤"
            msg += f"{idx}. {name}\n"
            msg += f"   战力：{power:,} | {atk_label}：{main_atk:,}\n\n"
        
        return True, msg
    
    async def get_wealth_ranking(self, limit: int = 10) -> Tuple[bool, str]:
        """
        财富排行榜（灵石）
        
        Args:
            limit: 显示数量
            
        Returns:
            (成功标志, 消息)
        """
        all_players = await self.db.get_all_players()
        
        if not all_players:
            return False, "❌ 暂无数据！"
        
        # 按灵石排序
        sorted_players = sorted(all_players, key=lambda p: p.gold, reverse=True)[:limit]
        
        msg = "📊 财富排行榜\n"
        msg += "━━━━━━━━━━━━━━━\n"
        
        for idx, player in enumerate(sorted_players, 1):
            name = _safe_name(player, player.user_id)
            msg += f"{idx}. {name}\n"
            msg += f"   灵石：{player.gold:,}\n\n"
        
        return True, msg
    
    async def get_sect_ranking(self, limit: int = 10) -> Tuple[bool, str]:
        """
        宗门排行榜（建设度）
        
        Args:
            limit: 显示数量
            
        Returns:
            (成功标志, 消息)
        """
        all_sects = await self.db.ext.get_all_sects()
        
        if not all_sects:
            return False, "❌ 暂无宗门数据！"
        
        # 显式按建设度排序，不依赖DB层的排序行为
        top_sects = sorted(all_sects, key=lambda s: s.sect_scale, reverse=True)[:limit]
        
        msg = "📊 宗门排行榜\n"
        msg += "━━━━━━━━━━━━━━━\n"
        
        for idx, sect in enumerate(top_sects, 1):
            owner = await self.db.get_player_by_id(sect.sect_owner)
            owner_name = _safe_name(owner, sect.sect_owner)
            members = await self.db.ext.get_sect_members(sect.sect_id)
            
            # 宗门名称也需要安全处理
            sect_name = sect.sect_name.replace("@", "＠")
            if len(sect_name) > MAX_NAME_LENGTH:
                sect_name = sect_name[:MAX_NAME_LENGTH] + "…"
            
            msg += f"{idx}. 【{sect_name}】\n"
            msg += f"   宗主：{owner_name}\n"
            msg += f"   建设度：{sect.sect_scale:,} | 成员：{len(members)}人\n\n"
        
        return True, msg
    
    async def get_deposit_ranking(self, limit: int = 10) -> Tuple[bool, str]:
        """
        存款排行榜（银行存款）
        
        Args:
            limit: 显示数量
            
        Returns:
            (成功标志, 消息)
        """
        rankings = await self.db.ext.get_deposit_ranking(limit)
        
        if not rankings:
            return False, "❌ 暂无存款数据！"
        
        msg = "📊 存款排行榜\n"
        msg += "━━━━━━━━━━━━━━━\n"
        
        for idx, item in enumerate(rankings, 1):
            uid = item["user_id"]
            player = await self.db.get_player_by_id(uid)
            name = _safe_name(player, uid)
            msg += f"{idx}. {name}\n"
            msg += f"   存款：{item['balance']:,} 灵石\n\n"
        
        return True, msg
    
    async def get_contribution_ranking(self, sect_id: int, limit: int = 10) -> Tuple[bool, str]:
        """
        宗门贡献度排行榜
        
        Args:
            sect_id: 宗门ID
            limit: 显示数量
            
        Returns:
            (成功标志, 消息)
        """
        sect = await self.db.ext.get_sect_by_id(sect_id)
        if not sect:
            return False, "❌ 宗门不存在！"
        
        members = await self.db.ext.get_sect_members(sect_id)
        
        if not members:
            return False, "❌ 宗门暂无成员！"
        
        # 按贡献度排序
        sorted_members = sorted(members, key=lambda p: p.sect_contribution, reverse=True)[:limit]
        
        # 宗门名称安全处理
        sect_name = sect.sect_name.replace("@", "＠")
        if len(sect_name) > MAX_NAME_LENGTH:
            sect_name = sect_name[:MAX_NAME_LENGTH] + "…"
        
        msg = f"📊 {sect_name} 贡献排行\n"
        msg += "━━━━━━━━━━━━━━━\n"
        
        for idx, member in enumerate(sorted_members, 1):
            name = _safe_name(member, member.user_id)
            # 使用安全映射获取职位名称，防止索引越界
            position_name = POSITION_MAP.get(member.sect_position, "成员")
            msg += f"{idx}. {name} ({position_name})\n"
            msg += f"   贡献度：{member.sect_contribution:,}\n\n"

        return True, msg

    # ===== v6.16 排行扩展 =====

    async def get_karma_ranking(self, limit: int = 10) -> Tuple[bool, str]:
        """功德榜 / 业力榜（二合一：正数功德榜，负数业力榜）"""
        all_players = await self.db.get_all_players()
        if not all_players:
            return False, "❌ 暂无数据！"

        goods = sorted([p for p in all_players if ((p.karma or 0) > 0)], key=lambda p: (p.karma or 0), reverse=True)[:limit]
        evils = sorted([p for p in all_players if ((p.karma or 0) < 0)], key=lambda p: (p.karma or 0))[:limit]

        msg = "📊 功德·业力榜\n━━━━━━━━━━━━━━━\n"
        msg += "【善】功德榜：\n"
        if goods:
            for idx, p in enumerate(goods, 1):
                msg += f"{idx}. {_safe_name(p, p.user_id)} 功德 {p.karma:+d}\n"
        else:
            msg += "  暂无行善之人……\n"
        msg += "【恶】业力榜：\n"
        if evils:
            for idx, p in enumerate(evils, 1):
                msg += f"{idx}. {_safe_name(p, p.user_id)} 业力 {p.karma}\n"
        else:
            msg += "  天下太平，无作恶之徒。\n"
        msg += "━━━━━━━━━━━━━━━\n💡 功德提升奇遇与突破，业力反之。/行善 可积德"
        return True, msg

    async def get_luck_ranking(self, limit: int = 10) -> Tuple[bool, str]:
        """气运榜：功德+转生+境界的综合气运值"""
        all_players = await self.db.get_all_players()
        if not all_players:
            return False, "❌ 暂无数据！"

        scored = []
        for p in all_players:
            luck = max(0, (p.karma or 0)) * 3 + (p.reincarnation_count or 0) * 20 + p.level_index
            if luck > 0:
                scored.append((p, luck))
        scored.sort(key=lambda x: x[1], reverse=True)
        top = scored[:limit]
        if not top:
            return False, "❌ 暂无数据！"

        msg = "🍀 气运榜（气运之子）\n━━━━━━━━━━━━━━━\n"
        medals = ["🥇", "🥈", "🥉"]
        for idx, (p, luck) in enumerate(top, 1):
            medal = medals[idx - 1] if idx <= 3 else f"{idx}."
            msg += f"{medal} {_safe_name(p, p.user_id)} 气运 {luck}（境界{p.level_index}·转生{p.reincarnation_count}·功德{max(0, p.karma or 0)}）\n"
        msg += "━━━━━━━━━━━━━━━\n💡 气运 = 功德×3 + 转生×20 + 境界。多行善、多历练！"
        return True, msg

    async def get_virtue_ranking(self, limit: int = 10) -> Tuple[bool, str]:
        """师德榜：传道者的荣耀"""
        all_players = await self.db.get_all_players()
        if not all_players:
            return False, "❌ 暂无数据！"
        teachers = sorted([p for p in all_players if (getattr(p, "virtue_points", 0) or 0) > 0],
                          key=lambda p: (p.virtue_points or 0), reverse=True)[:limit]
        if not teachers:
            return False, "🎓 师德榜暂无数据。\n💡 收徒并助弟子突破可累积师德（/拜师 了解详情）"
        msg = "🎓 师德榜（传道真人）\n━━━━━━━━━━━━━━━\n"
        for idx, p in enumerate(teachers, 1):
            msg += f"{idx}. {_safe_name(p, p.user_id)} 师德 {p.virtue_points or 0}\n"
        msg += "━━━━━━━━━━━━━━━\n💡 师德可在 /师德兑换 换取稀有奖励"
        return True, msg

    # ===== v3.52.5 图片卡片：结构化排行行数据 =====

    RANK_KINDS = ("level", "power", "wealth", "sect", "deposit", "contribution")

    async def _rank_entries(self, kind: str, sect_id: int = None) -> list:
        """返回**完整**排行条目（未截断）：[{'uid','name','detail','value'}]。

        v7.1：`get_rank_rows`（取前 N 展示）与 `get_my_rank`（算自己名次）共用同一份
        排序结果，保证「榜上看到的名次」和「我的排名」永远一致。
        """
        kind = (kind or "").lower()
        if kind == "level":
            players = await self.db.get_all_players()
            top = sorted(players, key=lambda p: p.experience, reverse=True)
            return [{"uid": p.user_id, "name": _safe_name(p, p.user_id),
                     "detail": f"境界：{p.get_level(self.config_manager)} | 修为：{int(p.experience):,}",
                     "value": int(p.experience)} for p in top]
        if kind == "power":
            players = await self.db.get_all_players()
            rows = []
            for p in players:
                combat = self.combat_mgr.calculate_atk(
                    p.experience, p.atkpractice, 0.0, p.physical_damage, p.magic_damage, p.cultivation_type
                )
                rows.append((combat, p))
            rows.sort(key=lambda x: x[0], reverse=True)
            return [{"uid": p.user_id, "name": _safe_name(p, p.user_id),
                     "detail": f"战力：{int(c):,}", "value": int(c)} for c, p in rows]
        if kind == "wealth":
            players = await self.db.get_all_players()
            top = sorted(players, key=lambda p: p.gold, reverse=True)
            return [{"uid": p.user_id, "name": _safe_name(p, p.user_id),
                     "detail": f"灵石：{p.gold:,}", "value": int(p.gold)} for p in top]
        if kind == "sect":
            sects = await self.db.ext.get_all_sects()
            rows = []
            for s in sorted(sects, key=lambda x: x.sect_scale, reverse=True):
                owner = await self.db.get_player_by_id(s.sect_owner)
                owner_name = _safe_name(owner, s.sect_owner)
                members = await self.db.ext.get_sect_members(s.sect_id)
                name = (s.sect_name or "").replace("@", "＠")
                if len(name) > MAX_NAME_LENGTH:
                    name = name[:MAX_NAME_LENGTH] + "…"
                rows.append({"uid": str(s.sect_id), "name": f"【{name}】",
                             "detail": f"宗主：{owner_name} | 建设度：{s.sect_scale:,} | 成员：{len(members)}人",
                             "value": int(s.sect_scale)})
            return rows
        if kind == "deposit":
            rankings = await self.db.ext.get_deposit_ranking(100000)
            rows = []
            for item in rankings:
                uid = item["user_id"]
                player = await self.db.get_player_by_id(uid)
                rows.append({"uid": uid, "name": _safe_name(player, uid),
                             "detail": f"存款：{item['balance']:,} 灵石",
                             "value": int(item["balance"])})
            return rows
        if kind == "contribution":
            if not sect_id:
                return []
            sect = await self.db.ext.get_sect_by_id(sect_id)
            if not sect:
                return []
            members = await self.db.ext.get_sect_members(sect_id)
            rows = []
            for m in sorted(members, key=lambda p: p.sect_contribution, reverse=True):
                rows.append({
                    "uid": m.user_id,
                    "name": f"{_safe_name(m, m.user_id)}（{POSITION_MAP.get(m.sect_position, '成员')}）",
                    "detail": f"贡献度：{m.sect_contribution:,}",
                    "value": int(m.sect_contribution)})
            return rows
        return []

    async def get_rank_rows(self, kind: str, limit: int = 10, sect_id: int = None):
        """返回指定排行的结构化行 (名次, 名称, 详情)，供图片卡片使用。

        返回 None 表示无数据（调用方应降级为文本路径）。"""
        entries = await self._rank_entries(kind, sect_id)
        if not entries:
            return None
        return [(i, e["name"], e["detail"]) for i, e in enumerate(entries[:limit], 1)]

    # ===== v7.1 我的排名 =====

    async def get_my_rank(self, kind: str, user_id: str, sect_id: int = None,
                          player: "Player" = None) -> Optional[dict]:
        """算玩家在指定榜单上的名次，返回 {'rank','total','detail','value'}。

        - sect 榜：按「我所在宗门」的名次算；
        - contribution 榜：按本宗成员贡献度算（未入宗则 None）；
        - 未上榜（如存款余额为 0）时 rank 为 None，但仍返回 total/人数。
        """
        kind = (kind or "").lower()
        uid = str(user_id) if user_id else ""
        if not uid:
            return None

        if kind == "contribution" and not sect_id:
            if player is None:
                player = await self.db.get_player_by_id(uid)
            sect_id = getattr(player, "sect_id", None) if player else None
            if not sect_id:
                return None

        entries = await self._rank_entries(kind, sect_id)
        if not entries:
            return None

        target = uid
        if kind == "sect":
            if player is None:
                player = await self.db.get_player_by_id(uid)
            my_sect = getattr(player, "sect_id", None) if player else None
            if not my_sect:
                return {"rank": None, "total": len(entries), "detail": "尚未加入宗门", "value": 0}
            target = str(my_sect)

        for i, e in enumerate(entries, 1):
            if str(e["uid"]) == target:
                return {"rank": i, "total": len(entries), "detail": e["detail"],
                        "value": e.get("value", 0), "name": e["name"]}

        # 没进榜（例如存款为 0、战力未计入）：给出当前数值说明
        cur = ""
        try:
            p = player or await self.db.get_player_by_id(uid)
            if kind == "level" and p:
                cur = f"修为 {int(p.experience):,}"
            elif kind == "wealth" and p:
                cur = f"灵石 {p.gold:,}"
            elif kind == "deposit":
                acc = await self.db.ext.get_bank_account(uid)
                cur = f"存款 {int((acc or {}).get('balance', 0)):,} 灵石"
            elif kind == "contribution" and player:
                cur = f"贡献度 {int(player.sect_contribution or 0):,}"
        except Exception:
            cur = ""
        return {"rank": None, "total": len(entries), "detail": cur, "value": 0}

    async def my_rank_line(self, kind: str, user_id: str, sect_id: int = None,
                           player: "Player" = None) -> str:
        """「我的排名」一行文本（卡片与文本共用）。"""
        from .self_rank import format_my_rank, MY_RANK_EMPTY

        kind = (kind or "").lower()
        if kind in ("karma", "luck", "virtue"):
            return await self._extra_my_rank_line(kind, user_id, player)

        unit = "个宗门" if kind == "sect" else "人"
        try:
            info = await self.get_my_rank(kind, user_id, sect_id=sect_id, player=player)
        except Exception:
            info = None
        if not info:
            return MY_RANK_EMPTY
        detail = info.get("detail", "")
        if kind == "sect" and info.get("rank"):
            detail = f"我的宗门，{detail}" if detail else ""
        elif kind == "sect" and not info.get("rank"):
            return format_my_rank(None, info.get("total"), empty_note=detail or "尚未加入宗门",
                                  unit=unit)
        empty = detail if detail else ""
        if empty and unit == "个宗门":
            empty = ""
        return format_my_rank(info.get("rank"), info.get("total"), detail, unit=unit,
                              empty_note=empty)

    async def _extra_my_rank_line(self, kind: str, user_id: str, player=None) -> str:
        """功德榜 / 气运榜 / 师德榜的「我的排名」。"""
        from .self_rank import format_my_rank
        uid = str(user_id or "")
        if player is None:
            player = await self.db.get_player_by_id(uid)
        if not player:
            return "🙋 我的排名：尚未踏入仙途"
        all_players = await self.db.get_all_players()

        if kind == "karma":
            karma = int(player.karma or 0)
            if karma > 0:
                board = sorted([p for p in all_players if (p.karma or 0) > 0],
                               key=lambda p: p.karma or 0, reverse=True)
                rank = next((i for i, p in enumerate(board, 1) if p.user_id == uid), None)
                return format_my_rank(rank, len(board), f"功德 {karma:+d}")
            if karma < 0:
                board = sorted([p for p in all_players if (p.karma or 0) < 0],
                               key=lambda p: p.karma or 0)
                rank = next((i for i, p in enumerate(board, 1) if p.user_id == uid), None)
                return format_my_rank(rank, len(board), f"业力 {karma}")
            return "🙋 我的排名：未上榜（功德 0，/行善 可积德）"

        if kind == "luck":
            scored = []
            for p in all_players:
                luck = max(0, (p.karma or 0)) * 3 + (p.reincarnation_count or 0) * 20 + p.level_index
                if luck > 0:
                    scored.append((p, luck))
            scored.sort(key=lambda x: x[1], reverse=True)
            rank = next((i for i, (p, _) in enumerate(scored, 1) if p.user_id == uid), None)
            my_luck = max(0, (player.karma or 0)) * 3 + (player.reincarnation_count or 0) * 20 + player.level_index
            return format_my_rank(rank, len(scored), f"气运 {my_luck}",
                                  empty_note=f"气运 {my_luck}，多行善历练可上榜")

        if kind == "virtue":
            board = sorted([p for p in all_players if (getattr(p, "virtue_points", 0) or 0) > 0],
                           key=lambda p: p.virtue_points or 0, reverse=True)
            rank = next((i for i, p in enumerate(board, 1) if p.user_id == uid), None)
            mine = getattr(player, "virtue_points", 0) or 0
            return format_my_rank(rank, len(board), f"师德 {mine}",
                                  empty_note=f"师德 {mine}，收徒并助弟子突破可累积")

        return "🙋 我的排名：暂无数据"
