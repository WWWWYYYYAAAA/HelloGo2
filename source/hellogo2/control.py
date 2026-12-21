"""高层控制逻辑。没有 SDK 依赖，可用虚拟时间离线测试。"""

import csv
import math
from dataclasses import dataclass
from typing import Optional

from .vision import Scene

L1 = 1 << 1
DEAD_ZONE = 0.15
MIN_CLEARANCE = 0.40  # m
MAX_SPEED = 0.25  # m/s
MAX_YAW = 0.6     # rad/s
ZERO = (0.0, 0.0, 0.0)
ACTIONS = {"palm": ("Hello", 5), "heart": ("Heart", 7),
           "victory": ("Dance1", 20), "double_index": ("Dance2", 35)}


def load_route(path):
    route = []
    with open(path, encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        header = next(rows, [])
        if header not in (["vx", "vy", "wz", "time"], ["vx", "vy", "wz", "duration"]):
            raise ValueError("轨迹表头应为 vx,vy,wz,time")
        for line, row in enumerate(rows, 2):
            vx, vy, wz, seconds = map(float, row)
            if (not all(math.isfinite(x) for x in (vx, vy, wz, seconds))
                    or seconds < 0.1 or math.hypot(vx, vy) > MAX_SPEED or abs(wz) > MAX_YAW):
                raise ValueError(f"轨迹第 {line} 行速度或时长越界")
            route.append(((vx, vy, wz), seconds))
    if not route:
        raise ValueError("轨迹不能为空")
    return route


@dataclass(frozen=True)
class Pad:
    stamp: float
    keys: int
    lx: float = 0
    ly: float = 0
    rx: float = 0
    ry: float = 0
    changes: int = 0
    via_state: bool = False
    linked: bool = False

    @property
    def axes(self):
        return self.lx, self.ly, self.rx, self.ry

    @property
    def centered(self):
        return all(abs(x) <= DEAD_ZONE for x in self.axes)

    def velocity(self):
        def axis(x):
            return math.copysign(max(0, abs(x) - DEAD_ZONE) / (1 - DEAD_ZONE), x)

        x, y = axis(self.ly), -axis(self.lx)
        scale = MAX_SPEED / max(1, math.hypot(x, y))
        return x * scale, y * scale, -axis(self.rx) * MAX_YAW


@dataclass(frozen=True)
class Inputs:
    pad: Optional[Pad] = None
    distance: float = math.nan
    range_stamp: float = -math.inf
    error: int = -1
    sport_stamp: float = -math.inf
    scene: Optional[Scene] = None
    mode: Optional[int] = None
    velocity: tuple = ZERO
    height: float = 0.0
    attitude: tuple = ()
    remote: Optional[Pad] = None

    def sport_fault(self, now, expected=None):
        if not 0 <= now - self.sport_stamp <= 0.5:
            return "等待运动状态"
        if self.error == 0:
            return ""
        # 部分 Go2 MCF 固件的 mode 固定为 0，error_code 随运动模式变化。
        # 只在本机验证过的手柄链路和站姿下兼容，保留原始状态值。
        if self.mode == 0 and self.error in (1001, 1002, 1004, 2006):
            return "请先用手柄让 Go2 站稳并进入行走模式"
        if self.mode != 0 or (self.error not in (100, 1013)
                              and self.error != expected):
            return f"运动状态不允许接管 ({self.error})"
        if not (self.remote and self.remote.linked and 0 <= now - self.remote.stamp <= 0.30):
            return "等待手柄连接确认"
        if not (0.20 <= self.height <= 0.45 and len(self.attitude) == 2
                and all(abs(angle) <= 0.5 for angle in self.attitude)
                and all(math.isfinite(v) for v in self.velocity)):
            return "请检查机身高度和姿态"
        return ""

    def fault(self, now, need_camera, expected=None):
        if not self.pad or not 0 <= now - self.pad.stamp <= 0.30:
            return "等待手柄"
        if self.pad.via_state and not self.pad.linked:
            return "等待手柄连接确认"
        if not all(math.isfinite(x) and abs(x) <= 1 for x in self.pad.axes):
            return "摇杆数据异常"
        sport = self.sport_fault(now, expected)
        if sport:
            return sport
        if not 0 <= now - self.range_stamp <= 0.5 or not math.isfinite(self.distance):
            return "测距缺失或无效"
        # 雷达可能将 0.40 m 编码为 float32 的 0.400000006。
        if self.distance <= MIN_CLEARANCE or math.isclose(self.distance, MIN_CLEARANCE, abs_tol=1e-7):
            return f"前方距离不足，需大于 {MIN_CLEARANCE:.2f} m"
        if need_camera and (not self.scene or not 0 <= now - self.scene.stamp <= 0.75):
            return "等待实时画面"
        return ""


class Controller:
    """每次 tick 只处理最新状态，SDK 调用交给 session。"""

    def __init__(self, session, route, *, drive=False, dance=False, look=False, announce=None):
        self.session = session
        self.route = route
        self.drive = drive
        self.dance = dance
        self.look = look
        self.announce = announce
        self.interacting = False
        self.l1_released = False
        self.ready = False
        self.hold_since = None
        self.pending_press = None
        self.last_tick = None
        self.lock_until = 0
        self.action = ""
        self.status = ""
        self._reset_route()

    def _reset_route(self):
        self.index = 0
        self.elapsed = 0
        self.playing = False
        self.last_seen = None
        self.gesture = ""
        self.gesture_since = None
        self.responded = False

    def _cancel(self, reason):
        self.ready = False
        self.hold_since = None
        self.pending_press = None
        self.session.release()
        self._set_interaction(False)
        self._reset_route()
        self.status = reason

    def _set_interaction(self, enabled):
        if self.interacting == enabled:
            return
        self.interacting = enabled
        if self.announce:
            self.announce("Gesture mode on." if enabled else "Gesture mode off.")

    def close(self):
        self._cancel("程序退出")

    def tick(self, now, inputs):
        dt = 0 if self.last_tick is None else now - self.last_tick
        self.last_tick = now
        expected = None
        if self.session.active:
            if now < self.lock_until and self.action == "Hello":
                expected = 1006
            elif self.session.moving:
                expected = 1005
        fault = inputs.fault(now, not self.drive, expected)
        pad = inputs.pad
        if not fault and not self.session.active and inputs.error and (
                math.hypot(*inputs.velocity[:2]) > 0.08 or abs(inputs.velocity[2]) > 0.15):
            fault = "请等待 Go2 静止"
        # 两路 DDS 回调没有固定先后。先看到状态帧时，短暂等待独立按键确认，
        # 不能把这段时间算入长按，也不能靠状态帧单独启动动作。
        if (not fault and self.ready and not self.session.active and self.hold_since is None
                and pad.via_state and pad.keys == L1 and pad.centered and dt <= 0.30):
            if self.pending_press is None:
                self.pending_press = now
            if now - self.pending_press <= 0.15:
                self.status = "等待手柄按键确认"
                return
        self.pending_press = None
        if not fault and pad.via_state:
            # SwitchJoystick 后有些固件只剩状态帧。只允许已接管的互动
            # 继续读取首次长按、松手和退出，驾驶始终要求独立数据。
            if self.session.active and self.drive:
                fault = "等待手柄按键确认"
            elif not self.session.active and pad.keys:
                fault = "等待手柄按键确认"
            elif not pad.centered:
                fault = "请松开所有按键并回中"
        # 防止在摇杆偏转时交回控制权，原厂控制可能立即执行偏转指令。
        if (self.session.active and pad and 0 <= now - pad.stamp <= 0.30
                and not pad.centered and all(math.isfinite(v) for v in pad.axes)
                and (fault or dt > 0.30 or not self.ready or not self.drive
                     or pad.keys != L1 or pad.changes != self.changes)):
            self.ready = False
            self.session.move(ZERO)
            self._set_interaction(False)
            self.status = "已请求停车，请回中摇杆以交还手柄"
            return
        if fault or dt > 0.30:
            self._cancel(fault or "控制循环超时")
            return

        if not self.session.active:
            if pad.keys == 0 and pad.centered:
                self.hold_since = None
                self.ready = now >= self.lock_until
                self.status = "原厂手动，单独长按 L1 接管" if self.ready else "已交还手柄，等待动作冷却"
                return
            if pad.keys != L1 or not self.ready or not pad.centered:
                self._cancel("请松开所有按键并回中")
                return
            if self.hold_since is None:
                self.hold_since = pad.stamp
                self.changes = pad.changes
                self.status = "确认 L1 长按"
                return
            if self.changes != pad.changes:
                self._cancel("按键已变化，请重新回中")
                return
            if pad.stamp - self.hold_since >= 1.0:
                remote = inputs.remote
                if remote and remote.linked and (remote.keys != L1 or not remote.centered):
                    self._cancel("按键已变化，请重新回中")
                    return
                self.session.acquire()
                self.acquired_at = self.session.clock()
                self.l1_released = False
                self.status = "等待接管后的手柄数据"
            return

        if not self.ready or pad.keys not in (0, L1):
            self._cancel("请松开所有按键并回中")
            return
        if self.drive:
            # 驾驶仍需持续按住 L1。
            if pad.keys != L1 or pad.changes != self.changes:
                self._cancel("请松开所有按键并回中")
            elif pad.stamp > self.acquired_at:
                self.status = "SDK 手动"
                self.session.move(pad.velocity())
            return

        # 首次放开只确认进入。若短按发生在两个控制周期之间，也能通过计数退出。
        released_now = not self.l1_released and pad.keys == 0
        if (self.l1_released and pad.keys == L1) or pad.changes - self.changes > int(released_now):
            self._cancel("已退出手势互动")
            return
        if released_now:
            self.l1_released = True
            self.changes = pad.changes
        if pad.stamp <= self.acquired_at:
            return
        self._set_interaction(True)
        if self.playing:
            self.elapsed += dt
        self.playing = False
        if now < self.lock_until:
            self.status = "等待动作完成"
            return
        scene = inputs.scene
        if scene.person:
            self._interact(scene, now)
        elif self.last_seen is not None and now - self.last_seen < 3:
            self.gesture = ""
            self.status = "等待行人离开"
        else:
            self.session.level()
            self.last_seen = None
            self.gesture = ""
            self.responded = False
            velocity, seconds = self.route[self.index]
            if self.elapsed >= seconds:
                self.index = (self.index + 1) % len(self.route)
                self.elapsed = 0
                velocity, _ = self.route[self.index]
            self.status = ("原地等待行人" if len(self.route) == 1 and velocity == ZERO
                           else f"轨迹 {self.index + 1}/{len(self.route)}")
            self.session.move(velocity)
            self.playing = True

    def _interact(self, scene, now):
        self.session.move(ZERO)
        self.status = "行人靠近，等待手势"
        self.last_seen = now
        if self.look and not self.session.tilted and not self.responded:
            self.session.look_up()
            return
        if scene.gesture != self.gesture:
            self.gesture = scene.gesture
            self.gesture_since = scene.stamp
        if not self.gesture:
            self.responded = False
            return
        if self.responded or scene.stamp - self.gesture_since < 0.4:
            return
        action, seconds = ACTIONS[self.gesture]
        if action.startswith("Dance") and not self.dance:
            self.status = "已识别舞蹈手势，舞蹈未启用"
            return
        self.session.level()
        self.session.action(action)
        self.action = action
        self.lock_until = now + seconds
        self.responded = True
        self.status = action
