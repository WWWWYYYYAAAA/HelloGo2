"""回放 Go2 静置、按键、关机和测距样本，不创建运动客户端。"""
import math
import struct
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from source.hellogo2.control import Controller, L1, ZERO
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
        for method in ("SwitchJoystick", "StopMove", "Move", "Hello", "Euler", "BalanceStand", "Heart", "Dance1", "Dance2"):
            getattr(self.sport, method).return_value = 0
        self.session = SportSession(self.sport, clock=lambda: self.now)
        self.ctrl = Controller(self.session, [(ZERO, 10)])
        self.frame()
        self.frame()

    def frame(self, keys=0, direct=False, flag=4, code=100, height=.32, distance=2.8,
              speed=0., roll=0., tick=None, gesture=""):
        self.now += .05
        raw = struct.pack("<2sH5f16x", b"UQ", keys, 0, 0, 0, 0, 0)
        self.sensors.on_remote(SimpleNamespace(wireless_remote=raw if flag == 4 else bytes(40),
                                               bit_flag=flag, tick=tick or round(self.now * 1000)))
        if direct:
            self.sensors.on_pad(SimpleNamespace(keys=keys, lx=0, ly=0, rx=0, ry=0))
        self.sensors.on_sport(SimpleNamespace(error_code=code, mode=0, body_height=height,
                              imu_state=SimpleNamespace(rpy=(roll, .03, .1)),
                              velocity=(speed, 0, 0), yaw_speed=0))
        self.sensors.on_range(SimpleNamespace(point=SimpleNamespace(x=distance)))
        x = self.sensors.snapshot(Scene(self.now, bool(gesture), gesture))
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
        for change in (dict(mode=1), dict(height=.07), dict(attitude=(.7, 0)),
                       dict(remote=None), dict(error=1002), dict(error=1001),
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

    def test_range_has_fixed_expiry(self):
        self.enter()
        stamp = self.frame().range_stamp
        for _ in range(6):
            x = self.frame(distance=math.inf)
            self.assertEqual(x.range_stamp, stamp)
            self.assertTrue(self.session.active)
        for _ in range(6):
            self.frame(distance=math.inf)
        self.assertFalse(self.session.active)

    def test_near_distance_stops_immediately(self):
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
        self.assertFalse(self.session.active)

    def test_enter_and_exit_while_blocked(self):
        say = self.ctrl.announce = Mock()
        self.ctrl.look = True
        self.frame(distance=.4)
        for _ in range(65):
            self.frame(L1, direct=True, distance=.4, gesture="palm")
        self.assertTrue(self.ctrl.interacting)
        self.assertTrue(self.ctrl.blocked)
        self.sport.BalanceStand.assert_called_once()
        self.sport.Euler.assert_any_call(0., -.15, 0.)
        self.sport.Hello.assert_called_once()
        self.sport.Move.assert_not_called()
        self.assertEqual(say.call_args_list, [call("Gesture mode on."),
                                              call("Please keep the area clear.")])
        self.frame(direct=True, distance=.4)
        for _ in range(23):
            self.frame(L1, direct=True, distance=.4)
        self.assertFalse(self.session.active)
        say.assert_called_with("Gesture mode off.")

    def test_clearance_jitter_and_fresh_gesture(self):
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
