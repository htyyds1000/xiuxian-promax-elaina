# tests/test_v7_4_balance.py
"""v7.4 玩法与经济大改回归测试。

覆盖：夺宝 CAS、镇妖塔扫荡日键、历练时长/休整/奖励、秘境 6 档与时长、
每日任务去 Boss + 境界过滤、世界 Boss 常驻与每日次数、悬赏按境界百分比、
炼丹缺料自动采购、种子商店与万物可种、丹阁过滤、云游商人真实价、
丹药境界倍率与 30% 上限取消、灵兽多栏/一键喂养/等级转移、洞天一键升级、
天骄榜总修为增量、切磋回合数与战报摘要。
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
PKG = ROOT.name

DataBase = __import__(f"{PKG}.data.data_manager", fromlist=["x"]).DataBase
MigrationManager = __import__(f"{PKG}.data.migration", fromlist=["x"]).MigrationManager
Player = __import__(f"{PKG}.models", fromlist=["x"]).Player

CONFIG_DIR = ROOT / "config"


def load_json(name):
    return json.loads((CONFIG_DIR / name).read_text(encoding="utf-8"))


def make_player(uid="u1", name="张三", level=1, gold=10_000_000, exp=0):
    p = Player(user_id=uid, user_name=name)
    p.level_index = level
    p.gold = gold
    p.experience = exp
    p.karma = 0
    p.atkpractice = 0
    p.physical_damage = 50
    p.magic_damage = 50
    p.physical_defense = 20
    p.magic_defense = 20
    p.mental_power = 100
    p.hp = 1000
    p.atk = 100
    p.weapon = ""
    p.armor = ""
    p.sect_id = 0
    p.title = ""
    p.permanent_bonus = ""
    p.life_skill = ""
    p.set_pills_inventory({})
    p.set_storage_ring_items({})
    return p


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.db = DataBase(os.path.join(self._tmpdir.name, "t.db"))
        await self.db.connect()
        await MigrationManager(self.db.conn, None).migrate()
        await self.db.ext.ensure_system_config_table()
        await self.db.ensure_performance_indexes()

    async def asyncTearDown(self):
        await self.db.close()
        self._tmpdir.cleanup()

    async def save(self, p: Player):
        await self.db.create_player(p)
        await self.db.update_player_fields(
            p.user_id, level_index=p.level_index, experience=p.experience,
            gold=p.gold, karma=p.karma, hp=p.hp, atk=p.atk)
        return p


# ============ 1. 夺宝 CAS ============

class TestTreasureGrab(Base):
    async def test_grab_after_spawn_succeeds(self):
        import random as _r
        from elainabot_xiuxian.managers.treasure_hunt_manager import TreasureHuntManager  # noqa
        mgr = self._treasure()
        mgr.SPAWN_CHANCE = 1.0
        old_random = _r.random
        _r.random = lambda: 0.0
        try:
            ok, _ = await mgr.try_spawn()
        finally:
            _r.random = old_random
        self.assertTrue(ok)

        p = await self.save(make_player("t1"))
        ok1, msg1 = await mgr.grab(p)
        self.assertTrue(ok1, msg1)                     # v7.4：新刷的宝物必须能抢到
        ok2, msg2 = await mgr.grab(p)
        self.assertFalse(ok2)
        self.assertIn("已被", msg2)

    async def test_grab_expired(self):
        mgr = self._treasure()
        await self.db.ext.set_system_config("treasure_active", json.dumps({
            "name": "千年灵芝", "desc": "x", "exp": 1, "gold": 0, "spawn_ts": 1,
            "expire_ts": int(time.time()) - 10, "claimed": False, "claimed_by": None,
        }, ensure_ascii=False))
        p = await self.save(make_player("t2"))
        ok, msg = await mgr.grab(p)
        self.assertFalse(ok)
        self.assertIn("过期", msg)

    def _treasure(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.treasure_hunt_manager")
        return mod.TreasureHuntManager(self.db)


# ============ 2. 镇妖塔扫荡日键 ============

class TestTowerSweepDaily(Base):
    async def test_sweep_key_has_date_and_resets(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.tower_manager")
        mgr = mod.TowerManager(self.db, None, None)
        key = mgr._sweep_key("u1")
        self.assertIn(time.strftime("%Y%m%d"), key)

        p = await self.save(make_player("u1"))
        await self.db.ext.set_system_config("tower_best_u1", "3")
        self.assertTrue(await self.db.ext.syscfg_claim_slot(key, 2))
        self.assertTrue(await self.db.ext.syscfg_claim_slot(key, 2))
        self.assertFalse(await self.db.ext.syscfg_claim_slot(key, 2))   # 当日第 3 次被拦
        # 次日（不同日期键）可再扫 2 次
        tomorrow = f"tower_sweep_u1_29991231"
        self.assertTrue(await self.db.ext.syscfg_claim_slot(tomorrow, 2))
        self.assertTrue(await self.db.ext.syscfg_claim_slot(tomorrow, 2))


# ============ 3. 历练配置 ============

class TestAdventureConfig(unittest.TestCase):
    def setUp(self):
        self.cfg = load_json("adventure_config.json")
        self.routes = self.cfg["routes"]

    def test_durations_under_30_minutes(self):
        self.assertTrue(self.routes)
        for r in self.routes:
            self.assertLessEqual(r["duration"], 1800, r["name"])

    def test_no_rest_cooldown(self):
        for r in self.routes:
            self.assertEqual(r["fatigue_cooldown"], 0, r["name"])

    def test_high_tier_rewards_are_huge(self):
        top = max(self.routes, key=lambda r: r.get("min_level", 0))
        minutes = max(1, top["duration"] // 60)
        total_exp = top["base_exp_per_min"] * minutes + top["completion_bonus"]["exp"]
        self.assertGreaterEqual(total_exp, 20_000_000)

    def test_reward_grows_with_level(self):
        by_level = {}
        for r in self.routes:
            minutes = max(1, r["duration"] // 60)
            total = r["base_exp_per_min"] * minutes + r["completion_bonus"]["exp"]
            lv = r.get("min_level", 0)
            by_level[lv] = max(by_level.get(lv, 0), total)
        self.assertGreater(by_level[30], by_level[10] * 100)


# ============ 4. 秘境 6 档（每两大境界一档）============

class TestRiftLadder(Base):
    async def test_six_tiers_starting_at_zhuji(self):
        rifts = await self.db.ext.get_all_rifts()
        self.assertEqual(len(rifts), 6)
        reqs = sorted(r.required_level for r in rifts)
        self.assertEqual(reqs, [10, 16, 22, 28, 32, 34])
        self.assertGreaterEqual(min(reqs), 10)      # 无筑基以下秘境
        for r in rifts:
            rewards = r.get_rewards()
            self.assertIn("duration", rewards)
            self.assertLessEqual(int(rewards["duration"]), 1800)
            self.assertGreater(rewards["exp"][1], rewards["exp"][0])

    async def test_rewards_scale_to_top(self):
        rifts = await self.db.ext.get_all_rifts()
        top = max(rifts, key=lambda r: r.required_level)
        self.assertGreaterEqual(top.get_rewards()["exp"][1], 50_000_000)

    async def test_daily_explores_default_unlimited(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.rift_manager")
        mgr = mod.RiftManager(self.db, None, None)
        self.assertEqual(mgr.daily_explores, 0)

    async def test_daily_limit_when_configured(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.rift_manager")

        class CM:
            rift_config = {"default_duration": 1800, "daily_explores": 2}

        mgr = mod.RiftManager(self.db, CM(), None)
        self.assertEqual(mgr.daily_explores, 2)
        p = await self.save(make_player("r1", level=12))
        for _ in range(2):
            ok, msg = await mgr.enter_rift("r1", 1)
            self.assertTrue(ok, msg)
            await self.db.ext.set_user_free("r1")
        ok, msg = await mgr.enter_rift("r1", 1)
        self.assertFalse(ok)
        self.assertIn("每日上限", msg)


# ============ 5. 每日任务 ============

class TestDailyTaskPool(Base):
    async def test_tian_pool_has_no_boss_task(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.daily_task_manager")
        pool = mod.DailyTaskManager.TASK_POOL["天"]
        self.assertFalse(any(t["type"] == "boss_damage" for t in pool))
        self.assertTrue(any(t["type"] == "explore_rift" for t in pool))

    async def test_low_level_not_offered_rift_task(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.daily_task_manager")
        mgr = mod.DailyTaskManager(self.db)
        ctx_low = {"boss_alive": True, "min_rift_level": 10, "player_level": 5}
        self.assertFalse(mgr._task_available("explore_rift", ctx_low))
        ctx_ok = {"boss_alive": True, "min_rift_level": 10, "player_level": 12}
        self.assertTrue(mgr._task_available("explore_rift", ctx_ok))

    async def test_migration_reset_all_tasks(self):
        # 迁移已跑过；这里验证「重置后无进行中任务」
        async with self.db.conn.execute("SELECT * FROM daily_tasks WHERE status = 1") as cur:
            rows = await cur.fetchall()
        self.assertEqual(list(rows), [])


# ============ 6. 世界 Boss ============

class TestWorldBoss(Base):
    def _mgr(self, daily_attacks=3, permanent=True):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.world_boss_manager")
        cfg = {"WORLD_BOSS_CONFIG": {"PERMANENT": permanent, "DAILY_ATTACKS": daily_attacks}}
        return mod.WorldBossManager(self.db, None, FakeRing({}), config=cfg)

    async def test_permanent_respawn_on_kill(self):
        mgr = self._mgr()
        self.assertTrue(mgr.permanent)
        boss = await self.save(make_player("b1", level=30, exp=10**9))
        ok, msg = await mgr.spawn_boss()
        self.assertTrue(ok, msg)
        # 直接调结算：击杀后应立刻出现新的存活 Boss
        async with self.db.conn.execute("SELECT boss_id FROM world_boss WHERE status=1") as cur:
            row = await cur.fetchone()
        boss_id = row[0]
        await self.db.conn.execute("UPDATE world_boss SET current_hp = 0, status = 2 WHERE boss_id = ?",
                                   (boss_id,))
        await self.db.conn.commit()
        await mgr.settle_boss_kill(boss_id, "b1")
        async with self.db.conn.execute("SELECT COUNT(*) FROM world_boss WHERE status=1") as cur:
            alive = (await cur.fetchone())[0]
        self.assertEqual(alive, 1)

    async def test_daily_attack_limit_configurable(self):
        mgr = self._mgr(daily_attacks=2)
        p = await self.save(make_player("b2", level=30, exp=10**9))
        ok, _ = await mgr.spawn_boss()
        self.assertTrue(ok)
        # 前两次可打（第 2 次受 5 分钟 CD 影响，这里只验证次数上限行为）
        ok1, _ = await mgr.challenge_boss(p)
        self.assertTrue(ok1)
        await self.db.conn.execute("DELETE FROM world_boss_damage")
        await self.db.conn.commit()
        key = f"boss_attack_b2_{time.strftime('%Y%m%d')}"
        await self.db.ext.set_system_config(key, "2")
        ok3, msg3 = await mgr.challenge_boss(p)
        self.assertFalse(ok3)
        self.assertIn("每日限 2 次", msg3)

    async def test_zero_means_unlimited(self):
        mgr = self._mgr(daily_attacks=0)
        p = await self.save(make_player("b3", level=30, exp=10**9))
        await mgr.spawn_boss()
        key = f"boss_attack_b3_{time.strftime('%Y%m%d')}"
        await self.db.ext.set_system_config(key, "999")
        ok, msg = await mgr.challenge_boss(p)
        self.assertTrue(ok, msg)


# ============ 7. 悬赏按境界百分比 ============

class TestBountyByRealm(Base):
    def _mgr(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.bounty_manager")
        cm = importlib.import_module(f"{PKG}.config_manager").ConfigManager(ROOT)
        return mod.BountyManager(self.db, None, config_manager=cm)

    async def test_high_level_only_gets_high_tiers(self):
        mgr = self._mgr()
        plan = mgr._get_difficulty_plan(30)
        self.assertEqual(sorted(plan), ["elite", "master"])
        plan_low = mgr._get_difficulty_plan(5)
        self.assertEqual(plan_low[0], "easy")

    async def test_reward_is_percent_of_realm_need(self):
        mgr = self._mgr()
        cm = mgr.config_manager
        level_data = cm.get_level_data()
        p = await self.save(make_player("q1", level=30))
        need = int(level_data[30]["exp_needed"])
        diff_cfg = mgr.difficulties["master"]
        tmpl = {"min_target": 3, "reward": {"stone": 1, "exp": 1}}
        reward = mgr._calculate_reward(tmpl, diff_cfg, p, 3)
        expect = int(round(need * diff_cfg["tier_ratio"]))
        self.assertAlmostEqual(reward["exp"], expect, delta=2)
        self.assertGreaterEqual(reward["exp"], int(need * 0.4))

    async def test_progress_factor_scales(self):
        mgr = self._mgr()
        p = await self.save(make_player("q2", level=30))
        diff_cfg = mgr.difficulties["master"]
        tmpl = {"min_target": 3}
        r1 = mgr._calculate_reward(tmpl, diff_cfg, p, 3)
        r2 = mgr._calculate_reward(tmpl, diff_cfg, p, 6)
        self.assertAlmostEqual(r2["exp"] / r1["exp"], 2.0, delta=0.05)

    async def test_templates_filtered_by_min_level(self):
        mgr = self._mgr()
        # 304 秘境侦察 min_level=10：L5 玩家抽不到它
        for _ in range(40):
            tpl = mgr._pick_template("normal", level_index=5)
            self.assertIsNotNone(tpl)
            self.assertNotEqual(tpl["id"], 304)
        # L25 玩家则可能抽到高境界模板
        tpl_ok = mgr._pick_template("master", level_index=25)
        self.assertIsNotNone(tpl_ok)
        self.assertGreaterEqual(int(tpl_ok.get("min_level", 0)), 0)


# ============ 8. 炼丹缺料自动采购 ============

class FakeRing:
    def __init__(self, items=None, fail_store=False):
        self.items = dict(items or {})
        self.fail_store = fail_store
        self.stored = []

    async def store_item(self, player, name, count=1, silent=True, **kw):
        if self.fail_store:
            return False, "full"
        self.items[name] = self.items.get(name, 0) + count
        self.stored.append((name, count))
        return True, "ok"

    async def retrieve_item(self, player, name, count=1):
        if self.items.get(name, 0) < count:
            return False, "not enough"
        self.items[name] -= count
        return True, "ok"

    def has_item(self, player, name, count=1):
        return self.items.get(name, 0) >= count

    def get_item_count(self, player, name):
        return self.items.get(name, 0)


class TestAlchemyAutoBuy(Base):
    def _mgr(self, ring, auto=True, markup=1.2):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.alchemy_manager")
        cm = importlib.import_module(f"{PKG}.config_manager").ConfigManager(ROOT)
        cfg = {"VALUES": {"ALCHEMY_AUTO_BUY": auto, "ALCHEMY_AUTO_BUY_MARKUP": markup}}
        return mod.AlchemyManager(self.db, cm, ring, config=cfg)

    async def _recipe_with_materials(self, mgr):
        for rid, r in mgr.recipes.items():
            mats = r.get("materials") or {}
            if any(k != "灵石" for k in mats):
                return rid, r
        self.skipTest("没有带材料的配方")

    async def test_auto_buy_success_with_enough_gold(self):
        ring = FakeRing({})
        mgr = self._mgr(ring)
        rid, recipe = await self._recipe_with_materials(mgr)
        p = await self.save(make_player("a1", level=40, gold=10 ** 9))
        ok, msg, _ = await mgr.craft_pill("a1", rid)
        self.assertTrue(ok, msg)
        self.assertIn("自动采购", msg)
        fresh = await self.db.get_player_by_id("a1")
        self.assertLess(fresh.gold, 10 ** 9)

    async def test_not_enough_gold_reports_gap_and_consumes_nothing(self):
        ring = FakeRing({})
        mgr = self._mgr(ring)
        rid, recipe = await self._recipe_with_materials(mgr)
        p = await self.save(make_player("a2", level=40, gold=1))
        ok, msg, _ = await mgr.craft_pill("a2", rid)
        self.assertFalse(ok)
        self.assertIn("还差", msg)
        fresh = await self.db.get_player_by_id("a2")
        self.assertEqual(fresh.gold, 1)          # 一分没扣
        self.assertEqual(ring.items, {})         # 一颗料没拿

    async def test_disabled_falls_back(self):
        ring = FakeRing({})
        mgr = self._mgr(ring, auto=False)
        rid, _ = await self._recipe_with_materials(mgr)
        await self.save(make_player("a3", level=40, gold=10 ** 9))
        ok, msg, _ = await mgr.craft_pill("a3", rid)
        self.assertFalse(ok)
        self.assertIn("材料不足", msg)


# ============ 9. 种子商店 + 万物可种 ============

class TestSeedShop(Base):
    def _mgr(self, ring=None):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.spirit_farm_manager")
        cm = importlib.import_module(f"{PKG}.config_manager").ConfigManager(ROOT)
        cfg = {"FARM_CONFIG": {"SEED_MARKUP": 1.15}}
        return mod.SpiritFarmManager(self.db, ring or FakeRing(), config=cfg, config_manager=cm)

    async def test_catalog_has_many_materials(self):
        mgr = self._mgr()
        self.assertGreaterEqual(len(mgr.herbs), 150)
        self.assertIn("万古铁", mgr.herbs)
        self.assertIn("灵草", mgr.herbs)

    async def test_buy_seed_deducts_gold_and_stores(self):
        ring = FakeRing({})
        mgr = self._mgr(ring)
        p = await self.save(make_player("s1", gold=1_000_000))
        price = mgr.seed_price("万古铁")
        self.assertTrue(price and price > 0)
        ok, msg = await mgr.buy_seed(p, "万古铁", 3)
        self.assertTrue(ok, msg)
        self.assertEqual(ring.items.get("万古铁"), 3)
        fresh = await self.db.get_player_by_id("s1")
        self.assertEqual(fresh.gold, 1_000_000 - price * 3)

    async def test_buy_seed_not_enough_gold(self):
        ring = FakeRing({})
        mgr = self._mgr(ring)
        p = await self.save(make_player("s2", gold=1))
        ok, msg = await mgr.buy_seed(p, "万古铁", 1)
        self.assertFalse(ok)
        self.assertIn("灵石不足", msg)
        self.assertEqual(ring.items, {})

    async def test_plant_new_material(self):
        ring = FakeRing({"万古铁": 2})
        mgr = self._mgr(ring)
        p = await self.save(make_player("s3", gold=100000))
        await mgr.create_farm(p)
        ok, msg = await mgr.plant_herb(p, "万古铁", 2)
        self.assertTrue(ok, msg)
        self.assertEqual(ring.items.get("万古铁"), 0)


# ============ 10. 丹阁过滤 + 购物境界限制 + 云游价格 ============

class TestShopRules(Base):
    def _shop(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.core.shop_manager")
        cm = importlib.import_module(f"{PKG}.config_manager").ConfigManager(ROOT)
        return mod.ShopManager({"VALUES": {}}, cm)

    async def test_pavilion_skips_useless_breakthrough_pills(self):
        shop = self._shop()
        items = shop.generate_pavilion_items(shop.get_pills_for_display, 20, player_level=15)
        bad = [it["name"] for it in items
               if (it.get("data") or {}).get("subtype") == "breakthrough"
               and int((it.get("data") or {}).get("target_level_index", 0) or 0) <= 15]
        self.assertEqual(bad, [])

    async def test_shop_purchase_has_no_level_gate(self):
        src = (ROOT / "handlers" / "shop_handler.py").read_text(encoding="utf-8")
        self.assertNotIn("境界不足，无法购买", src)
        self.assertNotIn("你的境界不足以驾驭此等神物", src)

    async def test_wander_merchant_uses_real_price(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.wander_merchant_manager")
        cm = importlib.import_module(f"{PKG}.config_manager").ConfigManager(ROOT)
        mgr = mod.WanderMerchantManager(self.db, None, None, config_manager=cm)
        goods = mgr._goods()
        self.assertTrue(goods)
        for g in goods:
            real = mgr._real_price(g["name"], 0)
            self.assertTrue(real > 0, g["name"])
            self.assertEqual(g["base"], real)
            self.assertEqual(g["price"], max(1, int(round(real * g["discount"]))))


# ============ 11. 丹药境界倍率 / 上限 ============

class TestPillRules(Base):
    def _mgr(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.core.pill_manager")
        cm = importlib.import_module(f"{PKG}.config_manager").ConfigManager(ROOT)
        cfg = {"VALUES": {"PILL_REALM_STEP": 0.1, "PILL_REALM_MIN_MULT": 0.1,
                          "PILL_REALM_MAX_MULT": 3.0, "PILL_ATTR_CAP": 0.0}}
        return mod.PillManager(self.db, cm, cfg)

    async def test_realm_multiplier(self):
        mgr = self._mgr()
        p = make_player("p1", level=12)
        self.assertAlmostEqual(mgr._realm_multiplier({"required_level_index": 15}, p), 1.3)
        self.assertAlmostEqual(mgr._realm_multiplier({"required_level_index": 10}, p), 0.8)
        self.assertAlmostEqual(mgr._realm_multiplier({"required_level_index": 12}, p), 1.0)

    async def test_use_pill_without_level_gate(self):
        mgr = self._mgr()
        p = await self.save(make_player("p2", level=1, exp=0))
        # 高境界修为丹（required_level_index 很高）也能服，且倍率 > 1
        high = None
        for name, data in (mgr.config_manager.exp_pills_data or {}).items():
            if int(data.get("required_level_index", 0) or 0) >= 20:
                high = data
                break
        if high is None:
            self.skipTest("没有高境界修为丹配置")
        inv = p.get_pills_inventory()
        inv[high["name"]] = 1
        p.set_pills_inventory(inv)
        await self.db.update_player_fields("p2", pills_inventory=p.pills_inventory)
        ok, msg = await mgr.use_pill(p, high["name"])
        self.assertTrue(ok, msg)
        fresh = await self.db.get_player_by_id("p2")
        self.assertGreater(fresh.experience, high.get("exp_gain", 0))   # 倍率 >1

    async def test_attr_cap_zero_means_no_cap(self):
        mgr = self._mgr()
        self.assertEqual(mgr._attr_cap_ratio(), 0.0)


# ============ 12. 灵兽：多栏 / 一键喂养 / 等级转移 ============

class TestPetKennel(Base):
    def _mgr(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.pet_manager")
        cfg = {"PET_CONFIG": {"KENNEL_SIZE": 3, "DAILY_TRANSFERS": 1},
               "VALUES": {"PET_FEED_GOLD_PER_LEVEL": 300}}
        return mod.PetManager(self.db, None, config=cfg)

    async def test_kennel_limit_and_swap_keeps_progress(self):
        mgr = self._mgr()
        p = await self.save(make_player("k1", gold=10 ** 7))
        for name in ("火灵狐", "冰晶兽", "噬金鼠"):
            ok, msg = await mgr.adopt_pet(p, name)
            self.assertTrue(ok, msg)
        ok, msg = await mgr.adopt_pet(p, "青龙幼崽")
        self.assertFalse(ok)                     # 第 4 只被栏位拦下
        self.assertIn("灵兽栏已满", msg)

        # 给火灵狐升级，然后换养到冰晶兽，火灵狐的等级必须保留
        pets = await mgr.list_pets("k1")
        fox = next(x for x in pets if x["pet_name"] == "火灵狐")
        await self.db.conn.execute("UPDATE player_pets SET level = 12, exp = 100 WHERE id = ?", (fox["id"],))
        await self.db.conn.commit()
        ok, msg = await mgr.swap_pet(p, "冰晶兽")
        self.assertTrue(ok, msg)
        active = await mgr.get_pet("k1")
        self.assertEqual(active["pet_name"], "冰晶兽")
        pets = await mgr.list_pets("k1")
        fox = next(x for x in pets if x["pet_name"] == "火灵狐")
        self.assertEqual(int(fox["level"]), 12)   # 进度保留

    async def test_one_click_feed_reaches_levelup(self):
        mgr = self._mgr()
        p = await self.save(make_player("k2", gold=10 ** 7))
        await mgr.adopt_pet(p, "火灵狐")
        before = await self.db.get_player_by_id("k2")
        ok, msg = await mgr.feed_pet_until_levelup(p, 1.0)
        self.assertTrue(ok, msg)
        pet = await mgr.get_pet("k2")
        self.assertEqual(int(pet["level"]), 2)   # 一次喂养直接升一级
        after = await self.db.get_player_by_id("k2")
        self.assertEqual(after.experience, before.experience)   # 不再消耗修为
        self.assertEqual(after.gold, before.gold - 5 * 300)     # Lv.1 需 5 次 × 300

    async def test_feed_single_no_exp_cost(self):
        mgr = self._mgr()
        p = await self.save(make_player("k3", gold=200000, exp=777))
        await mgr.adopt_pet(p, "火灵狐")
        ok, msg = await mgr.feed_pet(p, 1.0)
        self.assertTrue(ok, msg)
        fresh = await self.db.get_player_by_id("k3")
        self.assertEqual(fresh.experience, 777)              # 不再扣修为
        self.assertEqual(fresh.gold, 200000 - 100000 - 300)  # 契约 10 万 + 喂养 300

    async def test_level_transfer_once_per_day(self):
        mgr = self._mgr()
        p = await self.save(make_player("k4", gold=10 ** 7))
        await mgr.adopt_pet(p, "火灵狐")
        await mgr.adopt_pet(p, "冰晶兽")
        pets = await mgr.list_pets("k4")
        fox = next(x for x in pets if x["pet_name"] == "火灵狐")
        await self.db.conn.execute("UPDATE player_pets SET level = 15, exp = 200 WHERE id = ?", (fox["id"],))
        await self.db.conn.commit()

        ok, msg = await mgr.transfer_pet_level(p, "火灵狐", "冰晶兽")
        self.assertTrue(ok, msg)
        pets = await mgr.list_pets("k4")
        fox = next(x for x in pets if x["pet_name"] == "火灵狐")
        ice = next(x for x in pets if x["pet_name"] == "冰晶兽")
        self.assertEqual(int(ice["level"]), 15)
        self.assertEqual(int(fox["level"]), 1)

        # 当日第二次被拦
        ok2, msg2 = await mgr.transfer_pet_level(p, "冰晶兽", "火灵狐")
        self.assertFalse(ok2)
        self.assertIn("次数已用尽", msg2)

    async def test_transfer_requires_lower_target(self):
        mgr = self._mgr()
        p = await self.save(make_player("k5", gold=10 ** 7))
        await mgr.adopt_pet(p, "火灵狐")
        ok, msg = await mgr.transfer_pet_level(p, "火灵狐", "火灵狐")
        self.assertFalse(ok)


# ============ 13. 洞天一键升级 ============

class TestBlessedLandOneClick(Base):
    async def test_upgrade_to_max(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.blessed_land_manager")
        mgr = mod.BlessedLandManager(self.db)
        p = await self.save(make_player("d1", gold=1_000_000))
        ok, msg = await mgr.purchase_blessed_land(p, 1)
        self.assertTrue(ok, msg)
        ok, msg = await mgr.upgrade_blessed_land_to_max(p)
        self.assertTrue(ok, msg)
        land = await mgr.get_user_blessed_land("d1")
        self.assertEqual(int(land["level"]), 5)      # 小洞天满级 5
        fresh = await self.db.get_player_by_id("d1")
        self.assertEqual(fresh.gold, 1_000_000 - 10000 - 4 * 1000)

        ok2, msg2 = await mgr.upgrade_blessed_land_to_max(p)
        self.assertFalse(ok2)
        self.assertIn("最高等级", msg2)

    async def test_not_enough_gold_does_not_deduct(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.blessed_land_manager")
        mgr = mod.BlessedLandManager(self.db)
        p = await self.save(make_player("d2", gold=10000))
        ok, _ = await mgr.purchase_blessed_land(p, 1)
        self.assertTrue(ok)
        p = await self.db.get_player_by_id("d2")     # 重新读库（内存 gold 已过期）
        ok2, msg = await mgr.upgrade_blessed_land_to_max(p)
        self.assertFalse(ok2)
        self.assertIn("灵石不足", msg)
        fresh = await self.db.get_player_by_id("d2")
        self.assertEqual(fresh.gold, 0)


# ============ 14. 天骄榜总修为增量 ============

class TestSeasonBoard(Base):
    async def test_non_cultivation_exp_counts(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.season_manager")
        mgr = mod.SeasonManager(self.db)
        await mgr._save_state({"season_no": 1, "start_ts": int(time.time()),
                               "end_ts": int(time.time()) + 86400 * 30})
        p = await self.save(make_player("y1", exp=1000))
        # 第一次读取 → 建基线
        gains = await mgr._load_exp_scanned(1)
        self.assertEqual(gains.get("y1", 0), 0)
        # 通过"非闭关"来源加修为（例如签到/丹药）
        await self.db.add_player_exp("y1", 5000)
        gains = await mgr._load_exp_scanned(1)
        self.assertEqual(gains["y1"], 5000)


# ============ 15. 切磋 / 决斗 ============

class TestPvpRounds(unittest.TestCase):
    def test_pvp_runs_until_someone_dies(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.combat_manager")
        CM = mod.CombatManager
        s1 = mod.CombatStats(user_id="a", name="甲", hp=100, max_hp=100, mp=10, max_mp=10,
                             atk=30, defense=5, crit_rate=0)
        s2 = mod.CombatStats(user_id="b", name="乙", hp=100, max_hp=100, mp=10, max_mp=10,
                             atk=30, defense=5, crit_rate=0)
        res = CM.player_vs_player(s1, s2, combat_type=1)
        self.assertLessEqual(res["rounds"], CM.PVP_MAX_ROUNDS)
        self.assertTrue(res["player1_real_hp"] <= 0 or res["player2_real_hp"] <= 0,
                        "60 回合内应能分出胜负")

    def test_summary_hides_per_round_log(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.combat_manager")
        CM = mod.CombatManager
        result = {"winner": "a", "rounds": 37, "player1_real_hp": 62, "player2_real_hp": 0,
                  "combat_log": ["-- 第 1 回合 --", "xxx"]}
        text = CM.summarize_pvp(result, "甲", "乙", "a", 100, 100)
        self.assertIn("共 37 回合", text)
        self.assertIn("甲 获胜", text)
        self.assertNotIn("第 1 回合", text)


if __name__ == "__main__":
    unittest.main()


# ============ 16. 称号商店入册（v7.5 修「买到的称号不在我的称号里」）============

class TestTitleGrant(Base):
    """v7.5：师德兑换【传道真人】/ 贡献商店【宗门栋梁】必须写入称号档案，
    否则 /我的称号、/称号图鉴、/佩戴称号、称号加成全都拿不到。"""

    def _tm(self):
        import importlib
        return importlib.import_module(f"{PKG}.managers.title_manager").TitleManager(self.db)

    async def test_virtue_redeem_writes_title_archive(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.social_manager")
        mgr = mod.SocialManager(self.db)
        p = await self.save(make_player("t_tt1", level=20))
        await self.db.conn.execute("UPDATE players SET virtue_points=500 WHERE user_id='t_tt1'")
        await self.db.conn.commit()
        p = await self.db.get_player_by_id("t_tt1")

        ok, msg = await mgr.redeem_virtue(p, 3)
        self.assertTrue(ok, msg)
        fresh = await self.db.get_player_by_id("t_tt1")
        bonus = json.loads(fresh.permanent_bonus or "{}")
        self.assertIn("传道真人", (bonus.get("titles") or {}))
        self.assertIn("传道真人", fresh.title or "")
        # /我的称号 的渲染源就是档案
        self.assertIn("传道真人", self._tm().my_titles_summary(fresh))
        # 已入册 → 可以正常佩戴（原 bug 会报"你尚未拥有该称号"）
        tm = self._tm()
        ok2, msg2 = tm.equip_display(fresh, "传道真人")
        self.assertTrue(ok2, msg2)

    async def test_repeat_redeem_does_not_charge(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.social_manager")
        mgr = mod.SocialManager(self.db)
        p = await self.save(make_player("t_tt2", level=20))
        await self.db.conn.execute("UPDATE players SET virtue_points=800 WHERE user_id='t_tt2'")
        await self.db.conn.commit()
        p = await self.db.get_player_by_id("t_tt2")
        ok, _ = await mgr.redeem_virtue(p, 3)
        self.assertTrue(ok)
        before = (await self.db.get_player_by_id("t_tt2")).virtue_points
        p2 = await self.db.get_player_by_id("t_tt2")
        ok2, msg2 = await mgr.redeem_virtue(p2, 3)
        self.assertFalse(ok2)
        self.assertIn("已拥有", msg2)
        after = (await self.db.get_player_by_id("t_tt2")).virtue_points
        self.assertEqual(before, after)          # 不再白扣 300 师德

    async def test_legacy_display_title_is_healed(self):
        """老数据：只有 player.title、档案为空 → /我的称号 自动补录并落库。"""
        import importlib
        p = await self.save(make_player("t_tt3", level=20))
        await self.db.conn.execute(
            "UPDATE players SET permanent_bonus='{}', title='传道真人' WHERE user_id='t_tt3'")
        await self.db.conn.commit()
        p = await self.db.get_player_by_id("t_tt3")
        tm = self._tm()
        healed = tm.heal_display_titles(p)
        self.assertEqual(healed, ["传道真人"])
        msg = await tm.sync_missing_titles(p)      # 返回提示文本（不是元组）
        fresh = await self.db.get_player_by_id("t_tt3")
        bonus = json.loads(fresh.permanent_bonus or "{}")
        self.assertIn("传道真人", (bonus.get("titles") or {}))

    async def test_manual_titles_exist_in_catalog(self):
        import importlib
        data = importlib.import_module(f"{PKG}.managers.title_data")
        names = {t["name"] for t in data.TITLES}
        for n in ("传道真人", "宗门栋梁", "当代天骄"):
            self.assertIn(n, names, f"{n} 必须在称号图鉴里有定义")

    async def test_auction_title_shows_in_my_titles(self):
        import importlib
        p = await self.save(make_player("t_tt4", level=20))
        bonus = {"titles": {"传道真人": 1.0}, "auction_title": "万剑之主"}
        await self.db.conn.execute("UPDATE players SET permanent_bonus=? WHERE user_id='t_tt4'",
                                   (json.dumps(bonus, ensure_ascii=False),))
        await self.db.conn.commit()
        p = await self.db.get_player_by_id("t_tt4")
        text = self._tm().my_titles_summary(p)
        self.assertIn("万剑之主", text)

    async def test_sect_shop_title_writes_archive(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.sect_shop_manager")
        mgr = mod.SectShopManager(self.db)
        p = await self.save(make_player("t_tt5", level=20))
        await self.db.conn.execute("DELETE FROM sects WHERE sect_id=9")
        await self.db.conn.execute(
            "INSERT OR REPLACE INTO sects (sect_id, sect_name, sect_owner, sect_scale, sect_used_stone, "
            "sect_fairyland, sect_materials, mainbuff, secbuff, elixir_room_level, buildings) "
            "VALUES (9,'测试宗','t_tt5',100,0,0,0,0,0,3,'{\"炼丹房\": 3}')")
        await self.db.conn.execute(
            "UPDATE players SET sect_id=9, sect_contribution=9000 WHERE user_id='t_tt5'")
        await self.db.conn.commit()
        p = await self.db.get_player_by_id("t_tt5")
        sect = await self.db.ext.get_sect_by_id(9)
        ok, msg = await mgr.redeem(p, sect, 9)
        self.assertTrue(ok, msg)
        fresh = await self.db.get_player_by_id("t_tt5")
        bonus = json.loads(fresh.permanent_bonus or "{}")
        self.assertIn("宗门栋梁", (bonus.get("titles") or {}))


class TestAlchemyChargeV75(Base):
    """v7.5：缺料自动代购的费用必须真的落库（原实现只在内存扣、DB 只扣配方灵石 → 代购白送）。"""

    def _mgr(self, ring):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.alchemy_manager")
        cm = importlib.import_module(f"{PKG}.config_manager").ConfigManager(ROOT)
        cfg = {"VALUES": {"ALCHEMY_AUTO_BUY": True, "ALCHEMY_AUTO_BUY_MARKUP": 1.2}}
        return mod.AlchemyManager(self.db, cm, ring, config=cfg)

    async def test_auto_buy_cost_is_charged(self):
        ring = FakeRing({})
        mgr = self._mgr(ring)
        rid, recipe = None, None
        for i, r in mgr.recipes.items():
            if any(k != "灵石" for k in (r.get("materials") or {})):
                rid, recipe = i, r
                break
        self.assertIsNotNone(rid, "没有带材料的配方")
        await self.save(make_player("ch1", level=40, gold=10 ** 9))
        materials = recipe["materials"]
        ok, msg, _ = await mgr.craft_pill("ch1", rid)
        self.assertTrue(ok, msg)
        fresh = await self.db.get_player_by_id("ch1")
        spent = 10 ** 9 - fresh.gold
        base = int(materials.get("灵石", 0))
        self.assertGreater(spent, base)          # 必须比"配方灵石"多扣（代购费）


# ============ 17. 妖兽巢穴「洗劫」只能结算一次（全服灵石被磨成 1000 的元凶）============

class TestNestRaidOnceOnly(Base):
    """v7.5：巢穴活动过期未达标时，`/巢穴状态`、`/驰援巢穴` 每调用一次就会再洗劫一次
    （`_settle` 的 CAS 在第一次之后 expect_old == new_value，恒成立），
    反复几十上百次就把全服玩家灵石按 MIN_KEEP(1000) 压平。"""

    def _mgr(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.nest_defense_manager")
        return mod.NestDefenseManager(self.db)

    async def _expired_event(self, mgr):
        import time as _t
        await self.db.ext.delete_system_config("nest_state")
        await self.db.ext.delete_system_config("nest_progress")
        ok, _msg = await mgr.start()
        self.assertTrue(ok, _msg)
        state = await mgr.get_state()
        state["end_ts"] = int(_t.time()) - 10
        await self.db.ext.set_system_config(
            mgr.STATE_KEY, json.dumps(state, ensure_ascii=False))
        return state

    async def test_raid_happens_only_once(self):
        mgr = self._mgr()
        p = await self.save(make_player("n1", gold=150000))
        await self._expired_event(mgr)

        first = await mgr.get_status()
        self.assertIn("妖兽洗劫", first)
        gold_after_first = (await self.db.get_player_by_id("n1")).gold
        self.assertEqual(gold_after_first, 142500)          # 150000 × 0.95

        # 再刷 50 次：一分钱都不该再少
        for _ in range(50):
            msg = await mgr.get_status()
            self.assertNotIn("妖兽洗劫", msg)
        self.assertEqual((await self.db.get_player_by_id("n1")).gold, gold_after_first)

    async def test_contribute_after_settle_does_not_raid(self):
        mgr = self._mgr()
        p = await self.save(make_player("n2", gold=80000))
        await self._expired_event(mgr)
        await mgr.get_status()                              # 触发结算
        before = (await self.db.get_player_by_id("n2")).gold
        ok, msg = await mgr.contribute(p)
        self.assertFalse(ok)
        self.assertIn("已经结束", msg)
        self.assertEqual((await self.db.get_player_by_id("n2")).gold, before)

    async def test_can_start_new_event_after_settle(self):
        mgr = self._mgr()
        await self.save(make_player("n3", gold=50000))
        await self._expired_event(mgr)
        await mgr.get_status()                              # 结算并留下 settled 状态
        ok, msg = await mgr.start()
        self.assertTrue(ok, msg)                            # 原来这里永远失败（残留 state 被当成进行中）

    async def test_wealth_ranking_is_read_only(self):
        """灵石排行本身只读：跑多少次都不该动任何人的灵石。"""
        import importlib
        rm = importlib.import_module(f"{PKG}.managers.ranking_manager")
        cm = importlib.import_module(f"{PKG}.config_manager").ConfigManager(ROOT)
        combat = importlib.import_module(f"{PKG}.managers.combat_manager")
        mgr = rm.RankingManager(self.db, combat.CombatManager(), cm)
        await self.save(make_player("n4", gold=123456))
        for _ in range(3):
            ok, msg = await mgr.get_wealth_ranking()
            self.assertTrue(ok)
        self.assertEqual((await self.db.get_player_by_id("n4")).gold, 123456)


class TestAdminBulkGoldGuard(Base):
    """v7.5：/仙界管理 发灵石 全体 只允许正数（负数能一次抹平全服灵石）。"""

    async def test_bulk_negative_rejected(self):
        # 直接验证那条 SQL 语义：全体发放只走正数分支
        src = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("「全体」只支持发放正数灵石", src)
        self.assertIn("UPDATE players SET gold = MAX(0, gold + ?)", src)
        # 巢穴洗劫必须仍然只按保留比例衰减（不再出现 gold - gold*rate 这种易错写法）
        nest = (ROOT / "managers" / "nest_defense_manager.py").read_text(encoding="utf-8")
        self.assertIn("CAST(gold * ? AS INTEGER)", nest)
        self.assertNotIn("gold - CAST(gold * ? AS INTEGER)", nest)


# ============ 18. 灵石守卫（指令级全服灵石骤降回滚）============

class TestGoldGuard(Base):
    def _guard(self, cmd="测试指令", ratio=0.30):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.gold_guard")
        cfg = {"VALUES": {"GOLD_GUARD_ENABLED": True, "GOLD_GUARD_DROP_RATIO": ratio}}
        return mod.GoldGuard(self.db, cfg, cmd)

    async def test_mass_wipe_is_rolled_back(self):
        for uid, g in (("gg1", 150000), ("gg2", 80000), ("gg3", 30000), ("gg4", 20000)):
            await self.save(make_player(uid, gold=g))
        guard = self._guard("巢穴状态")
        await guard.snapshot()
        # 模拟"全服洗劫刷到底"：所有人被压到 1000
        await self.db.conn.execute("UPDATE players SET gold = 1000")
        await self.db.conn.commit()
        tripped, alert = await guard.check_and_guard()
        self.assertTrue(tripped)
        self.assertIn("已自动回滚", alert)
        for uid, g in (("gg1", 150000), ("gg2", 80000), ("gg3", 30000), ("gg4", 20000)):
            self.assertEqual((await self.db.get_player_by_id(uid)).gold, g)

    async def test_single_player_spend_not_tripped(self):
        await self.save(make_player("gs1", gold=200000))
        await self.save(make_player("gs2", gold=1000))
        await self.save(make_player("gs3", gold=1000))
        guard = self._guard("升级洞天")
        await guard.snapshot()
        await self.db.conn.execute("UPDATE players SET gold = 0 WHERE user_id='gs1'")
        await self.db.conn.commit()
        tripped, _alert = await guard.check_and_guard()
        self.assertFalse(tripped)            # 只有 1 个人掉钱 → 属于正常消费
        self.assertEqual((await self.db.get_player_by_id("gs1")).gold, 0)

    async def test_small_raid_not_tripped(self):
        for uid, g in (("gr1", 150000), ("gr2", 80000), ("gr3", 30000)):
            await self.save(make_player(uid, gold=g))
        guard = self._guard("巢穴状态")
        await guard.snapshot()
        # 合法洗劫：-5%
        await self.db.conn.execute("UPDATE players SET gold = CAST(gold * 0.95 AS INTEGER)")
        await self.db.conn.commit()
        tripped, _ = await guard.check_and_guard()
        self.assertFalse(tripped)            # 5% < 30% 阈值

    async def test_disabled_guard_does_nothing(self):
        import importlib
        mod = importlib.import_module(f"{PKG}.managers.gold_guard")
        for uid, g in (("gd1", 150000), ("gd2", 80000), ("gd3", 30000)):
            await self.save(make_player(uid, gold=g))
        g_obj = mod.GoldGuard(self.db, {"VALUES": {"GOLD_GUARD_ENABLED": False}}, "x")
        await g_obj.snapshot()
        await self.db.conn.execute("UPDATE players SET gold = 1000")
        await self.db.conn.commit()
        tripped, _ = await g_obj.check_and_guard()
        self.assertFalse(tripped)


# ============ 19. 轮回兑换支持数量 ============

class TestSamsaraBuyQuantity(Base):
    def _mgr(self):
        import importlib
        return importlib.import_module(f"{PKG}.managers.samsara_manager").SamsaraManager(self.db)

    def test_parse_args(self):
        mgr = self._mgr()
        self.assertEqual(mgr.parse_buy_args("1"), (1, 1, False))
        self.assertEqual(mgr.parse_buy_args("2 5"), (2, 5, False))
        self.assertEqual(mgr.parse_buy_args("2x5"), (2, 5, False))
        self.assertEqual(mgr.parse_buy_args("2×3"), (2, 3, False))
        self.assertEqual(mgr.parse_buy_args("2*4"), (2, 4, False))
        self.assertEqual(mgr.parse_buy_args("2 全部")[2], True)
        self.assertEqual(mgr.parse_buy_args("")[0], None)

    async def test_buy_multiple(self):
        mgr = self._mgr()
        p = await self.save(make_player("sb1", exp=0))
        await self.db.conn.execute("UPDATE players SET reincarnation_count=1 WHERE user_id='sb1'")
        await self.db.conn.commit()
        await mgr._add_jade("sb1", 350)          # 1 号商品 100 玉/份 → 可换 3 份
        p = await self.db.get_player_by_id("sb1")

        class Ev:
            def plain_result(self, t):
                self.t = t
                return t

        ev = Ev()
        async for _ in mgr.handle_buy(p, ev, "1 3"):
            pass
        self.assertIn("×3", ev.t)
        self.assertEqual(await mgr.get_jade("sb1"), 50)
        fresh = await self.db.get_player_by_id("sb1")
        self.assertEqual(fresh.experience, 300_000)      # 100000 × 3

    async def test_buy_all(self):
        mgr = self._mgr()
        p = await self.save(make_player("sb2", exp=0))
        await self.db.conn.execute("UPDATE players SET reincarnation_count=1 WHERE user_id='sb2'")
        await self.db.conn.commit()
        await mgr._add_jade("sb2", 250)          # 100/份 → 全部 = 2 份
        p = await self.db.get_player_by_id("sb2")
        buf = []

        class Ev:
            def plain_result(self, t):
                buf.append(t)
                return t

        async for _ in mgr.handle_buy(p, Ev(), "1 全部"):
            pass
        self.assertIn("×2", buf[0])
        self.assertEqual(await mgr.get_jade("sb2"), 50)

    async def test_insufficient_reports_max(self):
        mgr = self._mgr()
        p = await self.save(make_player("sb3", exp=0))
        await self.db.conn.execute("UPDATE players SET reincarnation_count=1 WHERE user_id='sb3'")
        await self.db.conn.commit()
        await mgr._add_jade("sb3", 150)          # 只能换 1 份
        p = await self.db.get_player_by_id("sb3")
        buf = []

        class Ev:
            def plain_result(self, t):
                buf.append(t)
                return t

        async for _ in mgr.handle_buy(p, Ev(), "1 5"):
            pass
        self.assertIn("最多可换", buf[0])
        self.assertEqual(await mgr.get_jade("sb3"), 150)   # 一分没扣
