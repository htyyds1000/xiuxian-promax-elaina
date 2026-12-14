# tests/test_state_actions.py
"""v7.0 状态退出按钮：状态 → 结束指令映射、剩余时间、提示文案回归测试"""
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from elainabot_xiuxian.models_extended import UserStatus  # noqa: E402
from elainabot_xiuxian.managers import state_actions  # noqa: E402


class FakeCD:
    def __init__(self, stype, scheduled_time=0):
        self.type = stype
        self.scheduled_time = scheduled_time


class FakeExt:
    def __init__(self, cd):
        self._cd = cd

    async def get_user_cd(self, uid):
        return self._cd


class FakeDB:
    def __init__(self, cd):
        self.ext = FakeExt(cd)


class StateActionsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        state_actions.clear_cache()

    async def test_idle_has_no_exit_row(self):
        info = await state_actions.state_exit_info(FakeDB(None), "U1")
        self.assertIsNone(info)
        self.assertIsNone(state_actions.exit_row_from_info(info))

    async def test_cultivating(self):
        info = await state_actions.state_exit_info(
            FakeDB(FakeCD(UserStatus.CULTIVATING)), "U1")
        self.assertEqual(info["actions"], ["出关"])
        self.assertEqual(info["status_name"], "闭关中")
        row = state_actions.exit_row_from_info(info)
        self.assertEqual([b["text"] for b in row], ["出关"])
        self.assertEqual(row[0]["data"], "/出关")
        self.assertEqual(row[0]["style"], 4)      # 主操作蓝底
        self.assertTrue(row[0]["enter"])

    async def test_adventuring_not_ready_prefers_early_exit(self):
        cd = FakeCD(UserStatus.ADVENTURING, int(time.time()) + 600)
        info = await state_actions.state_exit_info(FakeDB(cd), "U1")
        self.assertFalse(info["ready"])
        self.assertEqual(info["actions"][0], "提前退出")
        self.assertEqual(info["actions"][1], "完成历练")
        self.assertGreater(info["remaining"], 0)

    async def test_adventuring_ready_prefers_complete(self):
        cd = FakeCD(UserStatus.ADVENTURING, int(time.time()) - 5)
        info = await state_actions.state_exit_info(FakeDB(cd), "U1")
        self.assertTrue(info["ready"])
        self.assertEqual(info["actions"], ["完成历练", "提前退出"])

    async def test_rift_and_escort_and_sect_task(self):
        cases = {
            UserStatus.EXPLORING: ("退出秘境", "完成秘境探索"),
            UserStatus.DELIVERING: ("放弃押镖", "完成押镖"),
            UserStatus.SECT_TASK: ("完成宗门任务",),
        }
        for stype, expect in cases.items():
            state_actions.clear_cache()
            cd = FakeCD(stype, int(time.time()) + 300)
            info = await state_actions.state_exit_info(FakeDB(cd), "U1")
            self.assertEqual(tuple(info["actions"]), expect, msg=UserStatus.get_name(stype))

    async def test_no_jiekai_button(self):
        """解卡不进按钮行（用户明确要求）。"""
        for stype in (UserStatus.CULTIVATING, UserStatus.ADVENTURING,
                      UserStatus.EXPLORING, UserStatus.SECT_TASK, UserStatus.DELIVERING):
            state_actions.clear_cache()
            cd = FakeCD(stype, int(time.time()) + 300)
            info = await state_actions.state_exit_info(FakeDB(cd), "U1")
            self.assertNotIn("解卡", info["actions"])

    async def test_reserved_states_have_no_exit_command(self):
        for stype in (UserStatus.TRIBULATION, UserStatus.RAIDING, UserStatus.SECT_BATTLE):
            state_actions.clear_cache()
            info = await state_actions.state_exit_info(FakeDB(FakeCD(stype)), "U1")
            self.assertEqual(info["actions"], [])
            self.assertIsNone(state_actions.exit_row_from_info(info))
            self.assertIn("等待自动结束", state_actions.busy_hint_text(info))

    async def test_state_exit_line(self):
        cd = FakeCD(UserStatus.ADVENTURING, int(time.time()) + 600)
        info = await state_actions.state_exit_info(FakeDB(cd), "U1")
        line = state_actions.state_exit_line(info, cmd="签到")
        self.assertIn("当前状态「历练中」", line)
        self.assertIn("/提前退出", line)
        self.assertIn("剩余", line)
        # 触发指令本身就是该状态的正常流程 / 正文已含该指令时不再追加
        self.assertEqual(state_actions.state_exit_line(info, cmd="完成历练"), "")
        self.assertEqual(
            state_actions.state_exit_line(info, cmd="签到", content="请使用 /提前退出"), "")

    async def test_busy_hint_text(self):
        cd = FakeCD(UserStatus.DELIVERING, int(time.time()) + 90)
        info = await state_actions.state_exit_info(FakeDB(cd), "U1")
        text = state_actions.busy_hint_text(info)
        self.assertIn("/放弃押镖", text)
        self.assertIn("/完成押镖", text)
        self.assertIn("押镖中", text)
        self.assertIn("剩余", text)
        # 无状态时回落到通用文案
        self.assertIn("签到", state_actions.busy_hint_text(None))

    async def test_cache_reused(self):
        cd = FakeCD(UserStatus.CULTIVATING)
        db = FakeDB(cd)
        first = await state_actions.state_exit_info(db, "U2")
        cd.type = UserStatus.IDLE          # 改了底层对象，缓存期内仍返回旧值
        second = await state_actions.state_exit_info(db, "U2")
        self.assertIs(first, second)
        state_actions.clear_cache()
        self.assertIsNone(await state_actions.state_exit_info(db, "U2"))

    async def test_remaining_text_format(self):
        self.assertEqual(state_actions._remaining_text(0), "已可结算")
        self.assertEqual(state_actions._remaining_text(30), "剩余 1 分钟")
        self.assertEqual(state_actions._remaining_text(3600), "剩余 1 小时")
        self.assertEqual(state_actions._remaining_text(90000), "剩余 1 天 1 小时")


if __name__ == "__main__":
    unittest.main()
