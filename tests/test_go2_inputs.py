"""回放 Go2 静置、按键、关机和测距样本，不创建运动客户端。"""
import math
import struct
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from source.hellogo2.control import ACTIONS, FORWARD, Controller, GestureSettings, L1, L2, R1, ZERO
from source.hellogo2.dashboard import telemetry
from source.hellogo2.robot import Sensors, SportSession
from source.hellogo2.vision import Scene


class Go2Inputs(unittest.TestCase):
    def setUp(self):
        self.now = 1.0
        clock = patch("time.monotonic", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.sensors = Sensors()
        self.sport = Mock()
        for method in ("SwitchJoystick", "StopMove", "Move", "Hello", "Pose", "Euler", "BalanceStand", "Heart", "Dance1", "Dance2"):
            getattr(self.sport, method).return_value = 0
        self.session = SportSession(self.sport, clock=lambda: self.now)
        self.ctrl = Controller(self.session, [(ZERO, 10)])
        self.frame()
        self.frame()

    def frame(self, keys=0, direct=False, flag=4, code=100, height=.32, distance=2.8,
              speed=0., roll=0., tick=None, gesture="", person=False, pitch=.03, boxes=(), camera=True, lx=0.):
        self.now += .05
        raw = struct.pack("<2sH5f16x", b"UQ", keys, lx, 0, 0, 0, 0)
        self.sensors.on_remote(SimpleNamespace(wireless_remote=raw if flag == 4 else bytes(40),
                                               bit_flag=flag, tick=tick or round(self.now * 1000)))
        if direct:
            self.sensors.on_pad(SimpleNamespace(keys=keys, lx=lx, ly=0, rx=0, ry=0))
        self.sensors.on_sport(SimpleNamespace(error_code=code, mode=0, body_height=height,
                              imu_state=SimpleNamespace(rpy=(roll, pitch, .1)),
                              velocity=(speed, 0, 0), yaw_speed=0))
        self.sensors.on_range(SimpleNamespace(point=SimpleNamespace(x=distance)))
        scene = Scene(self.now, person or bool(gesture), gesture, boxes) if camera else None
        x = self.sensors.snapshot(scene)
        self.ctrl.tick(self.now, x)
        return x

    def enter(self):
        self.frame(L1)  # 状态帧先于独立按键到达
        for _ in range(25):
            self.frame(L1, direct=True)
        self.assertTrue(self.ctrl.interacting)
        for _ in range(10):
            self.frame(direct=True)
        for _ in range(40):
            x = self.frame()
        self.assertTrue(x.pad.via_state and x.pad.linked)
        self.assertTrue(self.ctrl.interacting)

    def test_l2_between_ticks_release_restarts_hold_and_r1_revokes_unlock(self):
        self.enter()
        self.ctrl.announce = Mock()
        for _ in range(17):
            self.frame(L2, direct=True)
        self.sensors.on_pad(SimpleNamespace(keys=0, lx=0., ly=0., rx=0., ry=0.))
        for _ in range(10):
            self.frame(L2, direct=True)
        self.assertIsNone(self.ctrl.unlocked_at)
        for _ in range(30):
            self.frame(L2, direct=True)
        self.frame(direct=True)
        self.ctrl.announce.assert_called_once_with("Jump and pounce unlocked.")
        self.assertIsNotNone(self.ctrl.unlocked_at)
        self.frame(R1, direct=True)
        self.assertIsNone(self.ctrl.unlocked_at)
        self.assertTrue(self.ctrl.interacting)

    def test_forward_after_pose_only_uses_new_distance_not_new_gesture(self):
        self.ctrl.look = True
        self.sport.FrontPounce.return_value = 0
        self.enter()
        for _ in range(24):
            self.frame(L2, direct=True)
        self.frame(person=True, direct=True)
        for _ in range(15):
            self.frame(code=1091, gesture="thumbs_down", pitch=-.2, distance=math.inf)
            if self.ctrl.pending_gesture:
                break
        self.assertIsNotNone(self.ctrl.pending_gesture)
        for _ in range(14):
            self.frame(distance=math.inf)
        self.sport.FrontPounce.assert_not_called()
        self.frame(distance=1.51)
        self.sport.FrontPounce.assert_called_once()
        self.assertIsNone(self.ctrl.unlocked_at)

    def test_linked_state_alone_can_interrupt_action(self):
        self.ctrl.dance = True
        self.enter()
        for _ in range(12):
            self.frame(gesture="double_index")
        self.sport.Dance2.assert_called_once()
        self.sport.reset_mock()
        self.frame(direct=True)
        for _ in range(20):
            self.frame(R1)
        self.assertTrue(self.ctrl.action_stopping)
        for _ in range(14):
            self.frame()
        self.assertFalse(self.ctrl.action_stopping)
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.sport.method_calls, [call.StopMove()])

    def test_default_after_pose_waits_for_level_not_range(self):
        self.ctrl.dance = True
        self.pose_without_range()
        for _ in range(12):
            self.frame(code=1091, gesture="victory", distance=math.inf, pitch=-.075)
        self.frame(gesture="victory", distance=math.inf, pitch=-.08)
        self.sport.Dance1.assert_not_called()
        self.frame(gesture="victory", distance=math.inf)
        self.sport.Dance1.assert_called_once()

    def test_toggle_after_idle(self):
        self.enter()
        self.frame(L1, direct=True)
        self.frame(direct=True)
        self.assertTrue(self.ctrl.interacting)
        for _ in range(23):
            self.frame(L1, direct=True)
        self.assertFalse(self.session.active)
        self.sport.SwitchJoystick.assert_called_with(True)

    def test_direct_topic_stops_after_switch(self):
        for _ in range(24):
            self.frame(L1, direct=True)
        for _ in range(20):
            self.frame(L1)
        self.assertTrue(self.ctrl.interacting)
        for _ in range(30):
            self.frame()
        self.assertTrue(self.ctrl.interacting)
        for _ in range(23):
            self.frame(L1)
        self.assertFalse(self.session.active)

    def test_drive_never_continues_on_state_only(self):
        self.ctrl.drive = True
        for _ in range(24):
            self.frame(L1, direct=True)
        self.assertTrue(self.session.active)
        for _ in range(10):
            self.frame(L1)
        self.assertFalse(self.session.active)

    def test_disconnect_overrides_recent_direct_input(self):
        self.enter()
        self.frame(direct=True)
        x = self.frame(flag=36, direct=True)
        self.assertIsNone(x.pad)
        self.assertFalse(self.session.active)
        self.sport.SwitchJoystick.assert_called_with(True)
        for _ in range(30):
            self.frame(L1, direct=True)
        self.assertFalse(self.session.active)

    def test_frozen_lowstate(self):
        self.enter()
        for _ in range(9):
            self.frame(tick=self.sensors.remote_tick, direct=True)
        self.assertFalse(self.session.active)

    def test_no_takeover_with_state_only(self):
        for _ in range(60):
            self.frame(L1)
        self.assertFalse(self.sport.method_calls)

    def test_mode_and_pose_gates(self):
        x = self.frame()
        self.assertTrue(self.ctrl.ready)
        status = telemetry(x, "", "", "")
        self.assertTrue(status["sport"]["ready"])
        self.assertEqual(status["sport"]["error"], 100)
        for change in (dict(mode=1), dict(height=.07), dict(attitude=(math.nan, 0)),
                       dict(remote=None), dict(error=1091), dict(error=1002), dict(error=1001),
                       dict(error=1006), dict(error=2006), dict(error=4123)):
            with self.subTest(change=change):
                self.assertTrue(replace(x, **change).fault(self.now, True))
        self.frame(speed=.25)
        self.assertFalse(self.ctrl.ready)
        self.frame(code=1013)
        self.assertTrue(self.ctrl.ready)

    def test_expected_hello_then_unexpected_state(self):
        self.enter()
        for _ in range(13):
            self.frame(gesture="palm")
        self.sport.Hello.assert_called_once()
        self.frame(code=1006)
        self.assertTrue(self.ctrl.interacting)
        self.frame(code=1001)
        self.assertFalse(self.ctrl.interacting)

    def test_heart_after_pose_survives_feedback_then_accepts_a_new_gesture(self):
        self.pose_without_range()
        for _ in range(12):
            self.frame(code=1091, gesture="heart", pitch=-.09)
            if self.ctrl.pending_gesture:
                break
        self.assertEqual(self.ctrl.status, "回正并确认姿态")
        self.sport.reset_mock()
        self.frame(gesture="heart")
        self.assertEqual(self.ctrl.status, "Love")
        self.frame(code=1006)
        for _ in range(210):  # 反馈持续时间超过 Love 的 9 秒冷却
            self.frame(code=2005, gesture="heart")
        self.assertTrue(self.ctrl.interacting and self.session.active)
        self.assertEqual(self.sport.method_calls, [call.Heart()])
        for _ in range(15):
            self.frame(gesture="heart")
        self.assertEqual(self.sport.method_calls, [call.Heart()])
        self.ctrl.look = False
        self.frame(person=True)
        for _ in range(12):
            self.frame(gesture="palm")
        self.assertEqual(self.sport.method_calls, [call.Heart(), call.Hello()])

    def test_love_and_scrape_stay_locked_across_posture_changes(self):
        for gesture, action in (("heart", "Heart"), ("two_fists", "Scrape")):
            with self.subTest(gesture=gesture):
                self.ctrl = Controller(self.session, [(ZERO, 1)])
                self.frame(direct=True)
                self.enter()
                getattr(self.sport, action).return_value = 0
                self.sport.reset_mock()
                for _ in range(12):
                    self.frame(gesture=gesture)
                self.assertEqual(self.ctrl.status, "等待动作完成，单按 R1 取消")
                for code, height, pitch in ((100, .13, -.6), (1006, .55, .7), (2005, .0, 0.),
                                            (2005, math.nan, math.nan), (100, .18, .1)):
                    x = self.frame(code=code, height=height, pitch=pitch, speed=.23)
                    self.assertTrue(self.ctrl.interacting and self.session.active)
                    self.assertTrue(telemetry(x, "", "", "", interacting=True,
                                              action_locked=True)["sport"]["ready"])
                for _ in range(195):
                    self.frame()
                self.assertTrue(self.ctrl.interacting)
                self.assertEqual(self.sport.method_calls, [getattr(call, action)()])
                for _ in range(23):
                    self.frame(L1, direct=True)
                self.assertFalse(self.session.active)

    def test_all_gestures_wait_for_motion_feedback_and_allow_l1_exit(self):
        for gesture, (action, _) in ACTIONS.items():
            with self.subTest(gesture=gesture):
                self.ctrl = Controller(self.session, [(ZERO, 1)], dance=True)
                self.frame()
                self.enter()
                method = "Heart" if action == "Love" else action
                getattr(self.sport, method).return_value = 0
                self.sport.reset_mock()
                if gesture in FORWARD:
                    for _ in range(24):
                        self.frame(L2)
                for _ in range(30):
                    self.frame(gesture=gesture, boxes=((.01, .15, .32, .7, .95),))
                    if self.ctrl.action:
                        break
                self.assertEqual(self.ctrl.action, action)
                for code in (1006, 2005, 1006, 2005):
                    self.frame(code=code)
                self.assertTrue(self.ctrl.interacting)
                self.assertEqual(self.sport.method_calls, [getattr(call, method)()])
                for _ in range(23):
                    self.frame(L1, code=2005)
                self.assertFalse(self.session.active)
                self.sport.SwitchJoystick.assert_called_once_with(True)

    def test_heart_feedback_does_not_hide_other_errors_or_allow_idle_takeover(self):
        self.enter()
        for _ in range(12):
            self.frame(gesture="heart")
        self.frame(code=1006)
        self.frame(code=2005)
        self.assertTrue(self.ctrl.interacting)
        self.frame(code=1001)
        self.assertFalse(self.session.active)
        self.frame(code=2005)
        self.assertFalse(self.ctrl.ready)

    def start_sit(self):
        self.sport.Sit.return_value = 0
        self.sport.RiseSit.return_value = 0
        self.enter()
        for _ in range(12):
            self.frame(gesture="fist")
        self.sport.Sit.assert_called_once_with()
        self.sport.reset_mock()

    def test_r1_cancels_automatic_rise_and_stays_in_gesture_mode(self):
        self.start_sit()
        self.frame(R1, code=1007, height=.16)
        for _ in range(130):
            self.frame(code=1007, height=.16)
        self.assertEqual(self.sport.method_calls, [call.StopMove()])
        self.assertTrue(self.ctrl.interacting)
        for _ in range(24):
            self.frame(L1, code=1007, height=.16)
        self.sport.SwitchJoystick.assert_called_once_with(True)

    def test_r1_cancels_rise_in_progress(self):
        self.start_sit()
        for _ in range(106):
            self.frame(code=1007, height=.16)
        self.sport.RiseSit.assert_called_once()
        self.frame(R1, code=1006)
        for _ in range(25):
            self.frame()
        self.assertEqual(self.sport.method_calls, [call.RiseSit(), call.StopMove()])
        self.assertTrue(self.ctrl.interacting)
        self.assertFalse(self.ctrl.action_stopping)

    def test_r1_stops_look_until_person_leaves(self):
        self.pose_without_range()
        self.sport.reset_mock()
        self.frame(R1, code=1091, pitch=-.1, person=True)
        for _ in range(32):
            self.frame(person=True)
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.sport.method_calls, [call.StopMove()])

    def test_sit_feedback_keeps_gesture_mode_until_standing(self):
        self.start_sit()
        for code in (1006, 2005, 100, 1013, 1006, 2005):
            self.frame(code=code, speed=.12)
            self.assertTrue(self.ctrl.interacting)
        # 跨过五秒冷却，保持握拳或镜头暂缺都不能触发动作。
        for code in (2005, 1007, 100):
            for _ in range(120):
                self.frame(code=code, height=.16, gesture="fist", camera=code != 2005)
            self.assertEqual(self.ctrl.action, "Sit")
            self.assertTrue(self.ctrl.interacting and self.session.active)
        for _ in range(18):
            self.frame(gesture="palm")
        self.assertFalse(self.sport.method_calls)
        self.frame(speed=.15)
        for _ in range(8):
            self.frame()
        self.assertEqual(self.ctrl.action, "Sit")
        for _ in range(6):
            self.frame()
        self.assertEqual(self.ctrl.action, "")
        for _ in range(12):
            self.frame(gesture="palm")
        self.assertEqual(self.sport.method_calls, [call.Hello()])
        self.assertTrue(self.ctrl.interacting)

    def test_sit_feedback_allows_l1_exit_and_does_not_allow_takeover(self):
        self.start_sit()
        for _ in range(120):
            self.frame(code=2005, height=.16, gesture="fist")
        for _ in range(99):
            self.frame(code=2005, height=.16)
        for _ in range(23):
            self.frame(L1, code=2005, height=.16)
        self.assertFalse(self.ctrl.interacting)
        self.assertEqual(self.sport.method_calls, [call.StopMove(), call.SwitchJoystick(True)])
        for code in (1006, 1007, 2005):
            self.frame(code=code)
            self.assertFalse(self.ctrl.ready)

    def test_five_seconds_without_fist_rises_once_then_resumes_gestures(self):
        self.start_sit()
        # 第一帧松拳时仍在 Sit 冷却期，不再额外等五秒。
        for _ in range(100):
            self.frame(code=1007, height=.16)
        self.sport.RiseSit.assert_not_called()
        for _ in range(2):
            self.frame(code=1007, height=.16)
        self.sport.RiseSit.assert_called_once_with()
        for _ in range(140):
            self.frame(code=2005, height=.16, gesture="palm")
        self.assertEqual(self.sport.method_calls, [call.RiseSit()])
        for _ in range(15):
            self.frame()
        self.assertTrue(self.ctrl.interacting and self.session.active)
        self.assertEqual(self.ctrl.action, "")
        for _ in range(12):
            self.frame(gesture="palm")
        self.assertEqual(self.sport.method_calls, [call.RiseSit(), call.Hello()])

    def test_sit_release_needs_five_continuous_seconds(self):
        self.start_sit()
        for interruption in (dict(gesture="fist"), dict(gesture="two_fists"),
                             dict(camera=False), dict(lx=.7), dict(keys=L1)):
            for _ in range(98):
                self.frame(code=1007, height=.16)
            self.frame(code=1007, height=.16, **interruption)
            self.sport.RiseSit.assert_not_called()
        for _ in range(105):
            self.frame(code=1007, height=.16, gesture="palm")
        self.assertEqual(self.sport.method_calls, [call.RiseSit()])

    def test_sit_release_ignores_held_frames_and_fists_outside_active_box(self):
        self.start_sit()
        for _ in range(100):
            self.frame(code=1007, height=.16, gesture="fist")
        for scene in (Scene(0, gesture="fist", hand_landmarks=(((.3, .4),) * 21,)),
                      Scene(0, held=True), Scene(0, person_gestures=("", "fist")),
                      Scene(0, person_gestures=("palm", "heart")), Scene(0, has_gestures=False)):
            for _ in range(98):
                self.frame(code=1007, height=.16)
            self.ctrl.tick(self.now, self.sensors.snapshot(replace(scene, stamp=self.now)))
            self.assertIsNone(self.ctrl.fist_absent_since)
        self.sport.RiseSit.assert_not_called()

    def test_sit_release_respects_enabled_clearance(self):
        self.start_sit()
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        for _ in range(120):
            self.frame(code=1007, height=.16, distance=.25)
        self.sport.RiseSit.assert_not_called()
        for _ in range(25):
            self.frame(code=1007, height=.16, distance=2.)
        self.sport.RiseSit.assert_called_once_with()

    def test_sit_waits_for_rpc_and_never_retries_failed_rise(self):
        from concurrent.futures import Future
        self.enter()
        sit, rise = Future(), Future()
        self.session.worker = Mock()
        self.session.worker.submit.side_effect = [sit, rise]
        for _ in range(12):
            self.frame(gesture="fist")
        for _ in range(120):
            self.frame(code=1007, height=.16)
        self.session.worker.submit.assert_called_once_with(self.sport.Sit)
        sit.set_result(0)
        self.frame(code=1007, height=.16)
        rise.set_result(3104)
        with patch("builtins.print"):
            for _ in range(140):
                self.frame(code=1007, height=.16)
        self.assertEqual(self.session.worker.submit.call_args_list,
                         [call(self.sport.Sit), call(self.sport.RiseSit)])
        self.assertIn("起身未确认", self.ctrl.status)
        self.assertTrue(self.ctrl.interacting)

    def test_unconfirmed_sit_does_not_issue_rise(self):
        from concurrent.futures import Future
        self.enter()
        result = Future()
        result.set_result(3104)
        self.session.worker = Mock()
        self.session.worker.submit.return_value = result
        with patch("builtins.print"):
            for _ in range(12):
                self.frame(gesture="fist")
            for _ in range(140):
                self.frame(code=1007, height=.16)
        self.session.worker.submit.assert_called_once_with(self.sport.Sit)
        self.assertTrue(self.ctrl.interacting)

    def test_sit_does_not_mask_other_faults(self):
        self.start_sit()
        self.frame(code=2005, flag=36)
        self.assertFalse(self.session.active)
        self.sport.SwitchJoystick.assert_called_once_with(True)

    def test_sit_after_look_up_never_restarts_route_or_replays_gesture(self):
        self.ctrl = Controller(self.session, [((.1, 0, 0), 10)])
        self.sport.Sit.return_value = 0
        self.frame()
        self.pose_without_range()
        for _ in range(12):
            self.frame(code=1091, gesture="fist", pitch=-.075, distance=math.inf)
            if self.ctrl.pending_gesture:
                break
        self.assertEqual(self.ctrl.status, "回正并确认姿态")
        self.frame(gesture="fist")
        self.assertEqual(self.ctrl.status, "Sit")
        self.sport.Sit.assert_called_once_with()
        self.sport.reset_mock()
        for code in (1006, 2005):
            self.frame(code=code)
        for _ in range(120):
            self.frame(gesture="fist")
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.ctrl.action, "Sit")
        for _ in range(90):
            self.frame()
        self.assertTrue(self.ctrl.interacting and self.ctrl.route_stopped)
        self.assertFalse(self.sport.method_calls)

    def test_range_has_fixed_expiry(self):
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        self.enter()
        stamp = self.frame().range_stamp
        for _ in range(6):
            x = self.frame(distance=math.inf)
            self.assertEqual(x.range_stamp, stamp)
            self.assertTrue(self.session.active)
        for _ in range(6):
            self.frame(distance=math.inf)
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.ctrl.status, "测距缺失或无效")
        self.frame()
        self.assertEqual(self.ctrl.status, "原地等待行人")

    def test_near_distance_stops_immediately(self):
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        self.enter()
        self.frame(distance=math.inf)
        for distance in (.60, .50, .45, .401):
            self.frame(distance=distance)
            self.assertTrue(self.session.active)
        self.frame(distance=.40)
        self.assertTrue(self.ctrl.interacting and self.ctrl.blocked)
        self.assertEqual(self.frame(distance=math.inf).distance, .40)
        for distance in (.400000006, .39, .01):
            self.frame(distance=distance)
            self.assertTrue(self.ctrl.blocked)
        self.frame(distance=0)
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.ctrl.status, "测距缺失或无效")

    def test_enter_and_exit_while_blocked(self):
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        say = self.ctrl.announce = Mock()
        self.ctrl.look = True
        self.frame(distance=.4)
        for _ in range(65):
            code = 1091 if self.session.pose_started is not None else 100
            self.frame(L1, direct=True, distance=.4, gesture="palm", code=code)
        self.assertTrue(self.ctrl.interacting)
        self.assertTrue(self.ctrl.blocked)
        self.sport.Pose.assert_called_once_with(True)
        self.assertGreater(self.sport.BalanceStand.call_count, 1)
        self.sport.Euler.assert_any_call(0., -.78, 0.)
        self.sport.Hello.assert_called_once()
        self.sport.Move.assert_called_once_with(0., 0., 0.)
        self.assertEqual(self.sport.method_calls[-1], call.Hello())
        self.assertEqual(say.call_args_list, [call("Gesture mode."),
                                              call("Please keep the area clear.")])
        self.frame(direct=True, distance=.4)
        for _ in range(23):
            self.frame(L1, direct=True, distance=.4)
        self.assertFalse(self.session.active)
        say.assert_called_with("Speed mode.")

    def test_clearance_jitter_and_fresh_gesture(self):
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        self.enter()
        say = self.ctrl.announce = Mock()
        self.ctrl.dance = True
        for i in range(80):
            self.frame(distance=.4 if i % 10 == 0 else .6, gesture="victory")
        say.assert_called_once_with("Please keep the area clear.")
        self.sport.Dance1.assert_not_called()
        for _ in range(14):
            self.frame(gesture="victory")
        self.assertFalse(self.ctrl.blocked)
        self.sport.Dance1.assert_not_called()
        for _ in range(10):
            self.frame(gesture="victory")
        self.sport.Dance1.assert_called_once()
        self.frame(distance=.3)
        self.assertEqual(say.call_count, 2)
        self.assertTrue(self.ctrl.interacting)
        self.frame(flag=36, distance=.3)
        self.assertFalse(self.session.active)

    def test_nearby_does_not_interrupt_hello(self):
        self.enter()
        for _ in range(14):
            self.frame(gesture="palm")
        self.sport.Hello.assert_called_once()
        self.sport.StopMove.reset_mock()
        self.frame(distance=.35, code=1006)
        self.sport.StopMove.assert_not_called()
        self.assertTrue(self.ctrl.interacting)

    def test_person_leaves_then_returns_in_pose_mode(self):
        self.ctrl.look = True
        self.enter()
        self.ctrl.announce = Mock()
        for visit in (1, 2):
            self.frame(person=True)
            self.assertEqual(self.sport.Pose.call_count, visit)
            self.frame(person=True)
            self.assertFalse(self.session.tilted)
            self.frame(person=True, code=1091)
            self.sport.Euler.assert_called_with(0., -.78, 0.)
            x = self.frame(person=True, code=1091, pitch=-.15)
            self.assertIn("已抬头", self.ctrl.status)
            sport = telemetry(x, "", "", "", expected=self.ctrl.expected)["sport"]
            self.assertTrue(sport["ready"])
            self.assertAlmostEqual(sport["pitch"], -8.594, places=2)
            for _ in range(43):
                self.frame(code=1091, pitch=-.15)
            self.sport.Euler.assert_called_with(0., 0., 0.)
            self.frame()
            self.assertTrue(self.ctrl.interacting)
            self.assertEqual(self.ctrl.status, "原地等待行人")
            self.ctrl.announce.assert_not_called()
            self.sport.SwitchJoystick.assert_called_once_with(False)
        for _ in range(23):
            self.frame(L1, direct=True)
        self.sport.SwitchJoystick.assert_called_with(True)
        self.ctrl.announce.assert_called_once_with("Speed mode.")

    def test_pose_timeout_keeps_interaction(self):
        self.ctrl.look = True
        self.enter()
        for _ in range(45):
            self.frame(person=True)
        self.assertTrue(self.ctrl.interacting)
        self.assertIn("抬头未确认", self.ctrl.status)
        self.sport.Pose.assert_called_once_with(True)
        self.sport.Euler.assert_not_called()
        for _ in range(14):
            self.frame(gesture="palm")
        self.sport.Hello.assert_called_once()

    def test_unconfirmed_pitch_and_fault(self):
        self.ctrl.look = True
        self.enter()
        self.frame(person=True)
        for _ in range(36):
            self.frame(person=True, code=1091)
        self.assertTrue(self.ctrl.interacting)
        self.assertTrue(self.ctrl.look_failed)
        self.sport.Euler.assert_called_with(0., 0., 0.)
        self.frame(person=True, code=1001)
        self.assertFalse(self.ctrl.interacting)

    def test_range_gap_during_look_and_exit_while_waiting(self):
        self.ctrl.look = True
        self.enter()
        self.frame(person=True)
        self.frame(person=True, code=1091)
        for i in range(240):
            self.frame(person=i % 6 != 0, code=1091, distance=math.inf, pitch=-.065)
        self.assertEqual(self.ctrl.status, "已抬头，等待手势")
        self.sport.Pose.assert_called_once_with(True)
        self.assertEqual(self.sport.method_calls[-480:],
                         [call.BalanceStand(), call.Euler(0., -.78, 0.)] * 240)
        self.sport.StopMove.assert_called_once()
        self.assertTrue(self.ctrl.interacting)
        self.frame(person=True, code=1091, pitch=-.14)
        self.assertEqual(self.ctrl.status, "已抬头，等待手势")
        self.sport.SwitchJoystick.assert_called_once_with(False)
        for _ in range(23):
            self.frame(L1, direct=True, code=1091, distance=math.nan)
        self.assertFalse(self.ctrl.interacting)
        self.sport.SwitchJoystick.assert_called_with(True)

    def pose_without_range(self):
        self.ctrl.look = True
        self.enter()
        self.frame(person=True)
        self.frame(person=True, code=1091)
        for _ in range(35):
            self.frame(person=True, code=1091, distance=math.inf, pitch=-.065)

    def test_leave_pose_without_range(self):
        self.pose_without_range()
        for _ in range(43):
            self.frame(code=1091, distance=math.inf, pitch=-.065)
        self.sport.Euler.assert_called_with(0., 0., 0.)
        self.sport.StopMove.assert_called_with()
        self.sport.SwitchJoystick.assert_called_once_with(False)
        for _ in range(80):
            self.frame()
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.ctrl.status, "原地等待行人")
        self.sport.Pose.assert_called_once_with(True)
        self.frame(person=True)
        self.assertEqual(self.sport.Pose.call_count, 2)

    def test_gesture_requires_new_range_after_pose(self):
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        self.pose_without_range()
        for _ in range(12):
            self.frame(code=1091, gesture="palm", distance=math.inf, pitch=-.075)
        self.assertIsNotNone(self.ctrl.pending_gesture)
        self.sport.Euler.assert_called_with(0., 0., 0.)
        self.frame(gesture="palm", distance=math.inf)
        self.sport.Hello.assert_not_called()
        self.frame(gesture="palm", pitch=-.08, distance=.4)
        self.sport.Hello.assert_not_called()
        self.frame(gesture="palm", distance=.4)
        self.sport.Hello.assert_called_once()
        self.assertTrue(self.ctrl.interacting)

    def test_no_replay_after_long_range_loss(self):
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        self.pose_without_range()
        for _ in range(12):
            self.frame(code=1091, gesture="palm", distance=math.inf, pitch=-.075)
        for _ in range(105):
            self.frame(gesture="palm", distance=math.inf)
        self.frame(gesture="palm")
        self.sport.Hello.assert_not_called()
        self.assertTrue(self.ctrl.interacting)

    def test_recheck_clearance_before_dance(self):
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        self.ctrl.dance = True
        self.pose_without_range()
        for _ in range(12):
            self.frame(code=1091, gesture="victory", distance=math.inf, pitch=-.075)
        self.frame(gesture="victory", distance=.4)
        self.sport.Dance1.assert_not_called()
        self.assertTrue(self.ctrl.interacting)

    def test_pose_rpc_timeout_needs_positive_state_confirmation(self):
        self.ctrl.look = True
        self.enter()
        self.sport.Pose.return_value = 3104
        self.frame(person=True)
        self.frame(person=True)
        self.sport.Euler.assert_not_called()
        self.frame(person=True, code=1091)
        self.sport.Pose.assert_called_once_with(True)
        self.sport.Euler.assert_called_once_with(0., -.78, 0.)

    def test_stationary_mode_arms_without_range_and_waits_for_data(self):
        self.ctrl.configure(GestureSettings(gesture_clearance=True))
        self.ctrl.look = True
        self.frame(distance=math.nan)
        for _ in range(25):
            self.frame(L1, direct=True, distance=math.nan, person=True)
        self.assertTrue(self.ctrl.interacting)
        self.sport.Pose.assert_not_called()
        self.sport.Move.assert_not_called()
        self.frame(direct=True, person=True)
        self.sport.Pose.assert_called_once_with(True)

    def test_pose_recovery_gap_does_not_cancel_route(self):
        self.ctrl.route = [((.1, 0, 0), 10)]
        self.ctrl.travels = True
        self.pose_without_range()
        for _ in range(43):
            self.frame(code=1091, distance=math.inf, pitch=-.07)
        self.frame(distance=math.inf)
        self.assertEqual(self.ctrl.status, "等待姿态复位")
        self.assertFalse(self.ctrl.route_stopped)
        self.assertTrue(self.ctrl.interacting)

    def test_reference_pitch_does_not_release_gesture_mode(self):
        self.ctrl.look = True
        self.enter()
        self.frame(person=True)
        self.frame(person=True, code=1091)
        self.sport.Euler.assert_called_once_with(0., -.78, 0.)
        for pitch in (-.51, -.75, -.78, -.8):
            x = self.frame(person=True, code=1091, pitch=pitch)
            self.assertTrue(self.ctrl.interacting)
            self.assertTrue(telemetry(x, "", "", "", expected=self.ctrl.expected)["sport"]["ready"])
        self.sport.SwitchJoystick.assert_called_once_with(False)
        for _ in range(23):
            self.frame(L1, direct=True, code=1091, pitch=-.78)
        self.assertFalse(self.ctrl.interacting)
        self.sport.Euler.assert_called_with(0., 0., 0.)
        self.sport.SwitchJoystick.assert_called_with(True)

    def test_pitch_sanity_before_takeover_and_invalid_imu(self):
        self.frame(pitch=-.75)
        self.assertFalse(self.ctrl.ready)
        self.frame()
        self.enter()
        self.frame(pitch=math.nan)
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.ctrl.status, "等待运动状态")
        self.frame(height=.17)
        self.assertEqual(self.ctrl.status, "原地等待行人")
        self.sport.SwitchJoystick.assert_called_once_with(False)

    def test_hold_until_two_seconds_of_empty_frames(self):
        self.pose_without_range()
        self.frame(person=True, code=1091, distance=math.inf, pitch=-.048)
        self.assertTrue(self.session.tilted)

        def sample(**kwargs):
            self.frame(code=1091, distance=math.inf, pitch=-.1, **kwargs)

        for _ in range(39):
            sample()
        # 远处仍能看见人体框，不能把“未靠近”当作“无人”。
        for _ in range(90):
            sample(boxes=((.1, .2, .12, .34, .85),))
        self.assertIsNone(self.ctrl.empty_since)
        for _ in range(38):
            sample()
        sample(person=True)
        for _ in range(30):
            sample()
        sample(camera=False)
        self.assertIsNone(self.ctrl.empty_since)
        for _ in range(40):
            sample()
        self.assertAlmostEqual(self.now - self.ctrl.empty_since, 1.95)
        self.assertEqual(self.sport.method_calls[-80:],
                         [call.BalanceStand(), call.Euler(0., -.78, 0.)] * 40)
        self.sport.Pose.assert_called_once_with(True)
        self.assertNotIn(call(0., 0., 0.), self.sport.Euler.call_args_list)
        sample()
        self.assertEqual(self.sport.method_calls[-2:], [call.Euler(0., 0., 0.), call.StopMove()])
        self.assertTrue(self.ctrl.interacting)
        self.sport.SwitchJoystick.assert_called_once_with(False)
        self.frame()
        self.assertEqual(self.ctrl.status, "原地等待行人")

    def test_refresh_without_camera_frame_change_and_stop_on_exit(self):
        self.ctrl.look = True
        self.enter()
        self.sport.reset_mock()
        self.frame(person=True)
        self.frame(person=True, code=1091)
        pair = [call.BalanceStand(), call.Euler(0., -.78, 0.)]
        self.assertEqual(self.sport.method_calls, [call.Move(0., 0., 0.), call.Pose(True)] + pair)
        self.sport.reset_mock()
        frame = Scene(self.now, True)
        x = self.sensors.snapshot(frame)
        for i in range(25):
            self.now += .02
            if i % 5 == 0:
                frame = Scene(self.now, True)
            pad = replace(x.pad, stamp=self.now)
            self.ctrl.tick(self.now, replace(x, pad=pad, remote=pad, sport_stamp=self.now,
                                            scene=frame, attitude=(0., -.28)))
        self.assertEqual(self.sport.method_calls, pair * 25)
        self.sport.reset_mock()
        for _ in range(22):
            self.frame(L1, direct=True, person=True, code=1091, pitch=-.28)
        self.assertNotIn(call.Euler(0., -.78, 0.), self.sport.method_calls)
        self.assertFalse(self.ctrl.interacting)

    def test_temporary_handoff_in_pose(self):
        self.pose_without_range()
        self.frame(code=1091, pitch=-.25, lx=.5, direct=True)
        self.assertTrue(self.ctrl.manual_override)
        self.assertEqual(self.sport.method_calls[-3:],
                         [call.Euler(0., 0., 0.), call.StopMove(), call.SwitchJoystick(True)])
        for _ in range(20):
            self.frame(code=1015, speed=.2, lx=.3, direct=True)
        for i in range(14):
            self.frame(direct=i < 6)
        self.assertTrue(self.ctrl.interacting)
        self.assertFalse(self.ctrl.manual_override)
        self.sport.SwitchJoystick.assert_called_with(False)

    def test_hello_feedback_lasts_longer_than_lock(self):
        self.enter()
        for _ in range(12):
            self.frame(gesture="palm")
        self.sport.reset_mock()
        for _ in range(120):
            self.frame(code=1006, distance=math.inf, camera=False)
        self.assertTrue(self.ctrl.interacting)
        self.assertEqual(self.sport.method_calls, [])
        self.frame()
        self.assertTrue(self.ctrl.interacting)

    def test_action_reply_timeout_never_resends_or_releases(self):
        from concurrent.futures import Future
        self.enter()
        future = Future()
        self.session.worker = Mock()
        self.session.worker.submit.return_value = future
        for _ in range(12):
            self.frame(gesture="palm")
        for _ in range(115):
            self.frame(code=1006, camera=False, distance=math.inf)
        self.assertTrue(self.ctrl.interacting)
        future.set_result(3104)
        with patch("builtins.print") as output:
            self.frame(code=1006)
            output.assert_called_once()
        self.frame()
        self.assertTrue(self.ctrl.interacting)
        self.session.worker.submit.assert_called_once_with(self.sport.Hello)
        self.sport.SwitchJoystick.assert_called_once_with(False)
        self.sport.StopMove.assert_called_once()

    def test_ready_gesture_survives_camera_reframing(self):
        self.pose_without_range()
        for _ in range(12):
            self.frame(code=1091, gesture="palm", distance=math.inf, pitch=-.27)
        for _ in range(20):
            self.frame(person=True, pitch=-.052)
        self.sport.Hello.assert_not_called()
        self.frame(person=True, pitch=-.03)
        self.sport.Hello.assert_called_once()
