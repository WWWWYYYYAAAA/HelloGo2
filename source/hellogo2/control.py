"""高层控制逻辑。没有 SDK 依赖，可用虚拟时间离线测试。"""

import csv
import math
from dataclasses import dataclass, replace
from typing import Optional

from .vision import Scene

R1 = 1 << 0
L1 = 1 << 1
R2 = 1 << 4
L2 = 1 << 5
DANCES = {"Dance1": 3.0, "Dance2": 1.0}  # 参考工程，音乐先于动作的秒数
HOLD_SECONDS = 1.0
CENTER_SECONDS = 0.5
CLEAR_SECONDS = 1.0
LOOK_RELEASE_SECONDS = 2.0
LEVEL_TIMEOUT = 5.0
GESTURE_MISS_LIMIT = 3
FIST_RELEASE_SECONDS = 5.0
POSE = 1091
# 本机在不同手势动作中都上报过这两个值。仅等待反馈消退，不据此认定动作成功。
ACTION_FEEDBACK = (1006, 2005)
DEAD_ZONE = 0.15
MIN_CLEARANCE = 0.40  # m
FORWARD_MIN = 1.50  # m
MAX_SPEED = 0.25  # m/s
MAX_YAW = 0.6     # rad/s
ZERO = (0.0, 0.0, 0.0)
ACTIONS = {
    "two_palms": ("Stretch", 7), "palm": ("Hello", 5),
    "heart": ("Love", 9), "two_fists": ("Scrape", 8),
    "thumbs_up": ("FrontJump", 5), "fist": ("Sit", 5),
    "thumbs_down": ("FrontPounce", 5),
    "victory": ("Dance1", 20), "double_index": ("Dance2", 42),
}
FORWARD = ("thumbs_up", "thumbs_down")


@dataclass(frozen=True)
class GestureSettings:
    allow_forward: bool = True
    gesture_clearance: bool = False
    distance: float = MIN_CLEARANCE
    forward_distance: float = FORWARD_MIN

    def __post_init__(self):
        if type(self.allow_forward) is not bool or type(self.gesture_clearance) is not bool:
            raise ValueError("动作开关应为布尔值")
        for value in (self.distance, self.forward_distance):
            if type(value) not in (float, int) or not 0.01 <= value <= 100:
                raise ValueError("距离应为 0.01 至 100 米")
        if self.forward_distance < max(FORWARD_MIN, self.distance):
            raise ValueError("前跳和前扑的距离不能小于 1.50 米或普通动作距离")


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
    last_other: float = -math.inf
    last_r2: float = -math.inf
    last_r1: float = -math.inf
    last_not_l2: float = -math.inf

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

    def sport_fault(self, now, expected=None, *, interacting=False, action_locked=False):
        if not 0 <= now - self.sport_stamp <= 0.5:
            return "等待运动状态"
        if self.error == 0:
            return ""
        # 部分 Go2 MCF 固件的 mode 固定为 0，error_code 随运动模式变化。
        # 只在本机验证过的手柄链路和站姿下兼容，保留原始状态值。
        if self.mode == 0 and self.error in (1001, 1002, 1004, 2006):
            return "请先用手柄让 Go2 站稳并进入行走模式"
        # 参考工程的动作锁期间由固件执行动作。瞬时运动模式、机身高度和 IMU 读数
        # 不得在此处触发 StopMove 或 SwitchJoystick。
        if action_locked:
            return ""
        if self.mode != 0 or (self.error not in (100, 1013)
                              and self.error != expected):
            return f"运动状态不允许接管 ({self.error})"
        if not (self.remote and self.remote.linked and 0 <= now - self.remote.stamp <= 0.30):
            return "等待手柄连接确认"
        if not interacting and not (0.20 <= self.height <= 0.45 and self.valid_motion):
            return "请检查机身高度和姿态"
        return ""

    @property
    def valid_motion(self):
        return (math.isfinite(self.height) and len(self.attitude) == 2
                and all(math.isfinite(a) for a in self.attitude)
                and all(math.isfinite(v) for v in self.velocity))

    @property
    def still(self):
        return math.hypot(*self.velocity[:2]) <= 0.08 and abs(self.velocity[2]) <= 0.15

    @property
    def too_close(self):
        return self.within(MIN_CLEARANCE)

    def within(self, threshold):
        # 雷达可能将 0.40 m 编码为 float32 的 0.400000006。
        return self.distance <= threshold or math.isclose(
            self.distance, threshold, rel_tol=1e-7, abs_tol=1e-7)

    def fault(self, now, need_camera, expected=None, *, require_clearance=True):
        return self.control_fault(now, expected) or self.perception_fault(
            now, need_camera, require_clearance)

    def control_fault(self, now, expected=None, *, interacting=False, action_locked=False):
        if not self.pad or not 0 <= now - self.pad.stamp <= 0.30:
            return "等待手柄"
        if self.pad.via_state and not self.pad.linked:
            return "等待手柄连接确认"
        if not all(math.isfinite(x) and abs(x) <= 1 for x in self.pad.axes):
            return "摇杆数据异常"
        return self.sport_fault(now, expected, interacting=interacting, action_locked=action_locked)

    def has_range(self, now):
        return (0 <= now - self.range_stamp <= 0.5 and math.isfinite(self.distance)
                and self.distance > 0)

    def perception_fault(self, now, need_camera, require_clearance, *, need_range=True):
        if need_range and not self.has_range(now):
            return "测距缺失或无效"
        if require_clearance and self.too_close:
            return f"前方距离不足，需大于 {MIN_CLEARANCE:.2f} m"
        if need_camera and (not self.scene or self.scene.held or not 0 <= now - self.scene.stamp <= 0.75):
            return "等待实时画面"
        return ""


class Controller:
    """每次 tick 只处理最新状态，SDK 调用交给 session。"""

    def __init__(self, session, route, *, drive=False, dance=False, look=False, announce=None, music=None,
                 allow_forward=True, gesture_clearance=False):
        self.session = session
        self.route = route
        self.travels = any(v != ZERO for v, _ in route)
        self.drive = drive
        self.dance = dance
        self.music = music
        self.settings = GestureSettings(allow_forward, gesture_clearance)
        self.look = look
        self.announce = announce
        self.interacting = False
        self.manual_override = False
        self.center_since = None
        self.wait_for_center = False
        self.l1_released = False
        self.ready = False
        self.hold_since = None
        self.pending_press = None
        self.expected = None
        self.last_tick = None
        self.lock_until = 0
        self.action = ""
        self.r2_seen = -math.inf
        self.r1_seen = -math.inf
        self.status = ""
        self._reset_route()

    def configure(self, settings):
        """在控制线程的两帧之间应用网页设置，不让旧手势触发新动作。"""
        if settings == self.settings:
            return
        self.settings = settings
        self._reset_forward()
        self.pending_gesture = None
        self.gesture = ""
        self.gesture_since = None
        self.responded = self.session.active
        self.blocked = False
        self.clear_since = None

    def _reset_forward(self):
        self.l2_since = None
        self.l2_handled = False
        self.unlocked_at = None

    def _forward_key(self, inputs, now, busy):
        pad, remote = inputs.pad, inputs.remote
        if pad.keys != L2:
            self.l2_since = None
            self.l2_handled = False
            return
        if (self.l2_handled or not self.settings.allow_forward or not pad.centered
                or (busy and self.unlocked_at is None)
                or (remote and remote.linked and (remote.keys != L2 or not remote.centered))):
            self.l2_since = None
            return
        # 两个控制周期之间松开再按，也必须重新计时。
        if self.l2_since is None or pad.last_not_l2 > self.l2_since:
            self.l2_since = pad.stamp
        if pad.stamp - self.l2_since < HOLD_SECONDS:
            return
        self.l2_handled = True
        unlock = self.unlocked_at is None
        self.unlocked_at = now if unlock else None
        if self.pending_gesture and self.pending_gesture[0] in FORWARD:
            self.pending_gesture = None
        if self.gesture in FORWARD:
            self.gesture = ""
            self.gesture_since = None
        print("前跳和前扑已解锁" if unlock else "前跳和前扑已锁定", flush=True)
        if self.announce:
            self.announce("Jump and pounce unlocked." if unlock else "Jump and pounce locked.")

    def _reset_route(self):
        self._reset_forward()
        self.fist_absent_since = None
        self.forward_reason = ""
        self.intro = None
        self.action_stopping = False
        self.look_cancelled = False
        self.stop_code = None
        self.settled_since = None
        self.exit_since = None
        self.wait_since = None
        self.blocked = False
        self.clear_since = None
        self.route_stopped = False
        self.index = 0
        self.elapsed = 0
        self.playing = False
        self.last_seen = None
        self.empty_since = None
        self.look_sent = None
        self.look_failed = False
        self.pending_gesture = None
        self.gesture = ""
        self.gesture_since = None
        self.gesture_box = None
        self.missed_frames = 0
        self.last_miss_stamp = None
        self.responded = False

    def _cancel(self, reason):
        if self.session.active and self.action:
            print(f"{self.action} 请求停止并交还手柄，原因是 {reason}", flush=True)
            if not self.action_stopping:
                self.session.stop_action_audio()
        self.manual_override = False
        self.center_since = None
        self.wait_for_center = False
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
            self.announce("Gesture mode." if enabled else "Speed mode.")

    def close(self):
        self._cancel("程序退出")

    def _give_manual_control(self):
        self.session.release()
        self._reset_route()
        self.route_stopped = self.travels
        self._set_interaction(False)
        self.manual_override = True
        self.center_since = None
        self.last_tick = self.session.clock()
        self.status = "速度模式，回中后恢复互动"

    def _manual_tick(self, inputs, fault, dt):
        pad = inputs.pad
        if fault or dt > 0.30:
            self._cancel(fault or "控制循环超时")
            return
        if pad.keys not in (0, L1) or self._unexpected_key(pad):
            self._cancel("请松开所有按键并回中")
            return
        if self._exit_requested(pad):
            self._cancel("已切换到速度模式")
            return
        remote = inputs.remote
        neutral = pad.centered and not pad.keys and not (
            remote and remote.linked and (remote.keys or not remote.centered))
        if (not neutral or inputs.error not in (0, 100, 1013) or not inputs.still
                or any(abs(angle) > 0.5 for angle in inputs.attitude)):
            self.center_since = None
            self.status = "速度模式，回中后恢复互动"
            return
        if self.center_since is None:
            self.center_since = pad.stamp
        self.status = "摇杆已回中，等待站稳"
        if pad.stamp - self.center_since >= CENTER_SECONDS:
            self.session.acquire()
            self.acquired_at = self.session.clock()
            self.manual_override = False
            self.ready = True
            self.changes = pad.changes
            self.l1_released = True
            self.status = "等待接管后的手柄数据"

    def _unexpected_key(self, pad):
        return (pad.last_other >= self.acquired_at
                or (pad.last_r2 >= self.acquired_at and pad.last_r2 > self.r2_seen))

    def _stop_action(self, pad):
        self.r2_seen = max(self.r2_seen, pad.last_r2)
        if self.action_stopping:
            return
        self.action_stopping = True
        self.unlocked_at = self.l2_since = None
        self.pending_gesture = None
        self.gesture = ""
        self.gesture_since = self.gesture_box = None
        self.fist_absent_since = self.settled_since = None
        self.look_cancelled = True
        self.look_sent = None
        self.responded = True
        self.playing = False
        self.route_stopped = self.travels
        # 还在识别或回正确认的手势只需撤销。已下发的动作由固件处理停止请求。
        if self.intro is not None:
            self.intro = None
            self.session.stop_action_audio()
            self.stop_code = 0
        elif (self.action or self.session.moving or self.session.tilted
                or self.session.pose_started is not None):
            self.stop_code = self.session.interrupt_action()
        else:
            self.stop_code = 0
        if self.stop_code:
            print(f"停止动作未确认，StopMove 返回 {self.stop_code}", flush=True)
        else:
            self.lock_until = 0
        self.stopped_at = self.session.clock()

    def _wait_action_stop(self, inputs, pending, now):
        # 不主动交还手柄，也不允许相同手势在中断后重新触发。
        if self.stop_code:
            self.status = "停止动作未确认，请检查真机并长按 L1 退出"
            return
        self.status = "已请求停止动作，等待站稳并松开按键"
        if self.action in ("Sit", "RiseSit") and (
                inputs.error == 1007 or 0 < inputs.height < .20):
            self.settled_since = None
            self.status = "已取消自动起身，长按 L1 交还手柄"
            return
        if (pending or inputs.pad.keys or not inputs.pad.centered
                or (inputs.remote and inputs.remote.linked
                    and (inputs.remote.keys or not inputs.remote.centered))
                or inputs.sport_stamp <= self.stopped_at or not inputs.still
                or inputs.error not in (0, 100, 1013)):
            self.settled_since = None
            return
        if self.settled_since is None:
            self.settled_since = inputs.sport_stamp
        if inputs.sport_stamp - self.settled_since < CENTER_SECONDS:
            return
        if (not inputs.scene or inputs.scene.held or not 0 <= now - inputs.scene.stamp <= .75
                or inputs.scene.stamp <= self.stopped_at or inputs.scene.gesture
                or inputs.scene.gesture_conflict):
            self.status = "动作取消后请放下手"
            return
        self.action = ""
        self.action_stopping = False
        self.gesture = ""
        self.gesture_since = None
        self.responded = False
        self.status = "已取消动作，等待手势"

    def _track_fist_release(self, inputs, now):
        # 使用相机帧时间。冷却期间也计时，旧图或识别中断不能当作松拳。
        scene = inputs.scene
        if (not scene or scene.held or not scene.has_gestures or not 0 <= now - scene.stamp <= .75
                or scene.gesture_conflict or scene.gesture in ("fist", "two_fists")
                or any(g in ("fist", "two_fists") for g in scene.person_gestures)
                or inputs.pad.keys or not inputs.pad.centered
                or (inputs.remote and inputs.remote.linked
                    and (inputs.remote.keys or not inputs.remote.centered))):
            self.fist_absent_since = None
        elif self.fist_absent_since is None or scene.stamp < self.fist_absent_since:
            self.fist_absent_since = scene.stamp

    def _wait_after_sit(self, inputs, now):
        if self.exit_since is not None:
            self.settled_since = None
            self.status = "继续按住 L1 退出互动"
            return
        self.status = "等待站稳，长按 L1 退出互动"
        if self.action == "Sit" and (inputs.error == 1007 or 0 < inputs.height < .20):
            self.settled_since = None
            if self.settings.gesture_clearance and inputs.has_range(now):
                self._check_clearance(inputs)
            if self.session.action_code != 0:
                self.status = "坐下未确认，长按 L1 交还手柄"
            elif not inputs.scene or inputs.scene.held or not 0 <= now - inputs.scene.stamp <= .75:
                self.status = "等待实时画面"
            elif self.fist_absent_since is None:
                self.status = "坐姿保持，松拳 5 秒后起身"
            elif inputs.scene.stamp - self.fist_absent_since < FIST_RELEASE_SECONDS:
                self.status = "松拳计时中，重新握拳可取消起身"
            elif self.settings.gesture_clearance and (not inputs.has_range(now) or self.blocked):
                self.status = "起身前请确认前方距离"
            elif inputs.still:
                # RiseSit 只用于本轮 Sit，提交后改为等待站姿，不补发起身请求。
                self._perform("RiseSit", 0, now)
            return
        if self.action == "RiseSit" and self.session.action_code != 0:
            self.status = "起身未确认，长按 L1 交还手柄"
            self.settled_since = None
            return
        if (inputs.error not in (0, 100, 1013) or not inputs.still
                or not 0.20 <= inputs.height <= 0.45 or len(inputs.attitude) != 2
                or not all(abs(angle) <= .5 for angle in inputs.attitude)
                or inputs.pad.keys or not inputs.pad.centered
                or (inputs.remote and inputs.remote.linked
                    and (inputs.remote.keys or not inputs.remote.centered))):
            self.settled_since = None
            return
        if self.settled_since is None:
            self.settled_since = inputs.sport_stamp
        if inputs.sport_stamp - self.settled_since < CENTER_SECONDS:
            return
        scene = inputs.scene
        if (not scene or scene.held or not 0 <= now - scene.stamp <= .75
                or scene.stamp <= self.settled_since):
            self.status = "等待实时画面"
            return
        if scene.gesture or scene.gesture_conflict:
            self.status = "请放下手后重试"
            return
        self.action = ""
        self.settled_since = None
        self.gesture = ""
        self.gesture_since = None
        self.responded = False
        self.route_stopped = self.travels
        self.status = "已站稳，等待手势"

    def tick(self, now, inputs):
        dt = 0 if self.last_tick is None else now - self.last_tick
        self.last_tick = now
        pending = self.session.action_pending()
        sitting = self.action in ("Sit", "RiseSit") and self.session.active
        feedback = self.session.active and bool(self.action) and inputs.error in ACTION_FEEDBACK
        busy = (pending or self.intro is not None or self.action_stopping or now < self.lock_until
                or (feedback and not sitting))
        if not busy and not sitting:
            if self.action in DANCES and self.session.active:
                self.session.stop_action_audio()
            self.action = ""
        expected = None
        if self.manual_override and inputs.error in (1005, 1015):
            expected = inputs.error
        elif self.session.active or self.manual_override:
            if inputs.error == POSE and (self.session.pose_started is not None
                                         or now < self.session.pose_until):
                expected = POSE
            elif feedback or (sitting and inputs.error == 1007):
                expected = inputs.error
            elif self.session.moving:
                expected = 1005
        self.expected = expected
        interacting = self.session.active and not self.drive
        action_locked = interacting and busy and self.intro is None and (bool(self.action) or self.action_stopping)
        fault = inputs.control_fault(now, expected, interacting=interacting, action_locked=action_locked)
        if self.manual_override:
            self._manual_tick(inputs, fault, dt)
            return
        # Pose 下可能停发 range_info。关闭手势测距时仅放行原地互动，
        # 驾驶、轨迹接管和执行行走段仍需新测距。
        holding_pose = (expected == POSE and self.session.pose_started is not None
                        and not self.drive and not self.session.moving)
        idle = not self.drive and not self.travels and not self.session.active
        in_gesture = self.session.active and (self.pending_gesture is not None
                                              or (inputs.scene and inputs.scene.interaction_target))
        if self.travels and self.session.moving and not inputs.has_range(now):
            self.route_stopped = True
        need_range = self.drive or self.settings.gesture_clearance or (self.travels and not in_gesture)
        missing = inputs.perception_fault(now, not self.drive, self.drive,
                                          need_range=need_range and not (holding_pose or idle))
        # 原地互动允许先进入模式。驾驶和轨迹在接管前仍需有效测距。
        if self.drive or not self.session.active:
            fault = fault or missing
        pad = inputs.pad
        # R1 优先于混按和推杆处理。即使相机或测距中断也能请求停车。
        if interacting and pad:
            tapped = (pad.last_r1 >= self.acquired_at and pad.last_r1 > self.r1_seen)
            legacy_stop = self.action in DANCES and (
                pad.keys == R2 or (pad.last_r2 >= self.acquired_at and pad.last_r2 > self.r2_seen))
            cancellable = (self.action or self.pending_gesture or self.gesture or self.travels
                           or self.unlocked_at is not None
                           or self.session.tilted or self.session.pose_started is not None
                           or (inputs.scene and (inputs.scene.gesture or (self.look and inputs.scene.person))))
            if legacy_stop or ((pad.keys == R1 or tapped) and cancellable):
                self._stop_action(pad)
                busy = True
            self.r1_seen = max(self.r1_seen, pad.last_r1)
            if pad.keys in (R1, L2) or (pad.keys == R2 and legacy_stop):
                pad = replace(pad, keys=0)
        # 站姿检查只用于开始接管和驾驶。手势互动中俯仰变化是预期动作。
        if (not fault and inputs.error and (not self.session.active or self.drive)
                and any(abs(angle) > 0.5 for angle in inputs.attitude)):
            fault = "请检查机身高度和姿态"
        if not fault and not self.session.active and inputs.error and not inputs.still:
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
        if (not fault and dt <= 0.30 and self.interacting and self.session.active
                and self.ready and pad.keys == 0 and not self._unexpected_key(pad)):
            if pad.centered:
                self.wait_for_center = False
            elif busy or sitting or self.wait_for_center:
                # 动作中推杆不移交，也不把这次偏转延迟到动作结束后执行。
                self.wait_for_center = True
                if sitting:
                    self.settled_since = None
                    self.fist_absent_since = None
                self.status = "等待动作完成" if busy else "请回中摇杆后再操作"
                return
            else:
                self._give_manual_control()
                return
        if not fault and pad.via_state:
            # 驾驶始终要求独立手柄数据，状态帧不能独立发起接管。
            if self.session.active and self.drive:
                fault = "等待手柄按键确认"
            elif not self.session.active and pad.keys:
                fault = "等待手柄按键确认"
            elif not pad.centered:
                fault = "请松开所有按键并回中"
        # 故障或混按时等摇杆回中，避免带着偏转值意外交还。
        if (self.session.active and pad and 0 <= now - pad.stamp <= 0.30
                and not pad.centered and all(math.isfinite(v) for v in pad.axes)
                and (fault or dt > 0.30 or not self.ready or not self.drive
                     or pad.keys != L1 or pad.changes != self.changes)):
            self.ready = False
            self.session.move(ZERO)
            # 确认交还后才播报 Speed mode。
            self.status = "已请求停车，请回中摇杆以交还手柄"
            return
        if fault or dt > 0.30:
            self._cancel(fault or "控制循环超时")
            return

        if not self.session.active:
            if pad.keys == 0 and pad.centered:
                self.hold_since = None
                self.ready = not busy
                self.status = "速度模式，单独长按 L1 接管" if self.ready else "速度模式，等待动作冷却"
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
            if pad.stamp - self.hold_since >= HOLD_SECONDS:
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
                self.status = "SDK 速度模式"
                self.session.move(pad.velocity())
            return

        if pad.stamp <= self.acquired_at:
            return
        if self._unexpected_key(pad):
            self._cancel("请松开所有按键并回中")
            return
        if self._exit_requested(pad):
            self._cancel("已切换到速度模式")
            return
        self._set_interaction(True)
        self._forward_key(inputs, now, busy or sitting)
        if inputs.error and not inputs.valid_motion and not action_locked:
            # 等待有效数据，不因单帧坏值退出互动或启动下一个动作。
            self.fist_absent_since = self.settled_since = None
            self._wait_for_data(now, "等待运动状态")
            return
        if self.action_stopping:
            self._wait_action_stop(inputs, pending, now)
            return
        if self.intro is not None:
            if self.exit_since is not None or missing or self.wait_for_center:
                self._stop_action(pad)
                self.status = "已取消动作，等待手势"
            else:
                self._dance_tick(now)
            return
        if self.action == "Sit":
            self._track_fist_release(inputs, now)
        if busy:
            if inputs.has_range(now):
                self._check_clearance(inputs)
            # 原厂动作自行执行，期间不再发送姿态、停车或摇杆切换请求。
            self.status = "等待动作完成，单按 R1 取消"
            if self.exit_since is not None:
                self.status = "继续按住 L1 退出互动"
            return
        if sitting:
            self._wait_after_sit(inputs, now)
            return
        if self.exit_since is not None:
            self.empty_since = None
            self.pending_gesture = None
        if self.pending_gesture and now - self.pending_gesture[1] >= LEVEL_TIMEOUT:
            self.pending_gesture = None
            self.responded = True
            self.status = "请放下手后重试"
            return
        if need_range and now < self.session.pose_until and not inputs.has_range(now):
            self.status = "等待姿态复位"
            return
        if missing:
            self._wait_for_data(now, missing)
            return
        self.wait_since = None
        if inputs.has_range(now):
            self._check_clearance(inputs)
        else:
            self.clear_since = None
        if self.exit_since is not None:
            self.session.move(ZERO)
            self.playing = False
            self.gesture = ""
            self.gesture_since = None
            self.status = "继续按住 L1 退出互动"
            return
        if self.playing:
            self.elapsed += dt
        self.playing = False
        if inputs.error == POSE and self.session.pose_started is None:
            self.status = "等待姿态复位"
            return
        scene = inputs.scene
        if self.pending_gesture is not None:
            self._confirm_gesture(inputs, now)
            return
        was_tilted = self.session.tilted
        if self._brief_gesture_miss(scene):
            # 不用空帧触发动作，保持下面的姿态刷新。
            self.status = "等待手势恢复"
        elif scene.interaction_target:
            self.empty_since = None
            self._interact(inputs, now)
        elif self.last_seen is not None and self._hold_for_person(scene, now):
            self.gesture = ""
            self.gesture_since = None
        else:
            leaving_pose = self.session.pose_started is not None
            self.session.level()
            self.look_sent = None
            self.look_failed = False
            self.look_cancelled = False
            self.gesture = ""
            self.responded = False
            if leaving_pose:
                self.status = "等待姿态复位"
                return
            # 回正和移动分开计时，显式加载的行走轨迹仍需等满原来的 3 秒。
            if self.travels and self.last_seen is not None and now - self.last_seen < 3:
                self.status = "暂未看到行人，保持互动"
                return
            self.last_seen = None
            self.empty_since = None
            if self.blocked and not self.travels:
                self.status = "请保持周围空旷，仍可抬头和招手"
                return
            if self.route_stopped:
                self.status = "轨迹已停，重新进入互动后可启动"
                return
            velocity, seconds = self.route[self.index]
            if self.elapsed >= seconds:
                self.index = (self.index + 1) % len(self.route)
                self.elapsed = 0
                velocity, _ = self.route[self.index]
            self.status = ("原地等待行人" if len(self.route) == 1 and velocity == ZERO
                           else f"轨迹 {self.index + 1}/{len(self.route)}")
            self.session.move(velocity)
            self.playing = True

        # 单次 Euler 目标在实机上约一秒就会失效。只在仍持有姿态时续发，
        # 包括两秒无人宽限期。回正、动作、退出和异常路径均不再续发。
        if was_tilted and self.session.tilted and (
                self.session.pose_started is None or inputs.error == POSE):
            self.session.look_up()
            if self.look_sent is None and len(inputs.attitude) == 2 and inputs.attitude[1] > -0.05:
                self.status = "正在抬头"

    def _hold_for_person(self, scene, now):
        # 靠近才触发抬头。抬头后检测框可能缩小，只要画面里还有人就维持姿态。
        if self.session.tilted and scene.boxes:
            self.last_seen = now
            self.empty_since = None
            self.status = "保持抬头，等待手势"
            return True
        if self.empty_since is None:
            self.empty_since = scene.stamp
        self.status = "暂未看到行人，保持互动"
        return scene.stamp - self.empty_since < LOOK_RELEASE_SECONDS

    def _exit_requested(self, pad):
        # 持续按住进入键不会退出。两次短按之间即使只松开一帧，也重新计时。
        if not pad.keys:
            self.l1_released = True
            self.exit_since = None
        elif self.l1_released or pad.changes - self.changes >= 2:
            self.l1_released = True
            if self.exit_since is None or pad.changes != self.changes:
                self.exit_since = pad.stamp
        self.changes = pad.changes
        return self.exit_since is not None and pad.stamp - self.exit_since >= HOLD_SECONDS

    def _wait_for_data(self, now, reason):
        # 无效图像不能作为无人帧。
        self.empty_since = None
        if self.wait_since is None:
            self.wait_since = now
            self.playing = False
            self.route_stopped = self.travels
            self.clear_since = None
            self.gesture = ""
            self.gesture_since = None
            if self.session.moving:
                self.session.stop()
        if now - self.wait_since >= 3:
            self.session.level()
            self.look_sent = None
            self.look_failed = True
            self.last_seen = None
        self.status = "继续按住 L1 退出互动" if self.exit_since is not None else reason

    def _check_clearance(self, inputs):
        # 网页阈值只影响手势，行走的停车阈值独立且固定。
        if self.travels and inputs.too_close:
            self.route_stopped = True
            if self.session.moving:
                self.session.stop()
        if not self.settings.gesture_clearance:
            return
        if inputs.within(self.settings.distance):
            self.clear_since = None
            if not self.blocked:
                self.blocked = True
                if self.announce:
                    self.announce("Please keep the area clear.")
        elif self.blocked:
            # 以有效测距的时间戳为准，重复读到同一帧不会推进计时。
            if self.clear_since is None:
                self.clear_since = inputs.range_stamp
            if inputs.range_stamp - self.clear_since >= CLEAR_SECONDS:
                self.blocked = False
                self.clear_since = None

    def _look(self, inputs, now):
        """按控制周期等待姿态反馈，不阻塞 L1 和安全检查。"""
        if self.look_failed:
            self.status = "抬头未确认，仍可识别手势"
            return
        if not self.session.tilted:
            if self.session.pose_started is None and inputs.error in (100, 1013):
                self.session.request_pose()
            started = self.session.pose_started
            if started is not None and (inputs.error != POSE or inputs.sport_stamp <= started):
                self.status = "等待进入姿态模式"
                if now - started >= 1.5:
                    self.session.level()
                    self.look_failed = True
                return
            if self.settings.gesture_clearance and not inputs.has_range(now):
                self.session.level()
                self.look_failed = True
                return
            self.session.look_up()
            self.look_sent = self.session.clock()
            self.status = "正在抬头"
            return
        if len(inputs.attitude) == 2 and inputs.attitude[1] <= -0.05:
            # 1.5 秒只用于首次确认，已确认后不因俯仰读数波动而主动回正。
            self.look_sent = None
            self.status = "已抬头，等待手势"
        elif self.look_sent is None:
            self.status = "保持抬头，等待手势"
        elif now - self.look_sent >= 1.5:
            self.session.level()
            self.look_failed = True
            self.status = "抬头未确认，仍可识别手势"
        else:
            self.status = "正在抬头"

    def _brief_gesture_miss(self, scene):
        # 50 Hz 控制循环可能重复看到同一帧，按相机时间戳去重。
        if not self.gesture or self.responded or scene.gesture or scene.gesture_conflict:
            self.missed_frames = 0
            self.last_miss_stamp = None
            return False
        if scene.stamp != self.last_miss_stamp:
            self.last_miss_stamp = scene.stamp
            self.missed_frames += 1
        return self.missed_frames < GESTURE_MISS_LIMIT

    def _changed_person(self, scene):
        # YOLO 框的顺序可能每帧变化。按水平位置区分相邻的人，允许抬头造成的上下偏移。
        prev, curr = self.gesture_box, scene.gesture_box
        if not prev or not curr:
            return False
        return abs((prev[0] + prev[2]/2) - (curr[0] + curr[2]/2)) > min(prev[2], curr[2])/2

    def _wait_for_one_person(self):
        self.pending_gesture = None
        self.gesture = ""
        self.gesture_since = None
        self.status = "多人同时做手势，请一次一人"

    def _interact(self, inputs, now):
        scene = inputs.scene
        self.session.move(ZERO)
        self.status = "行人靠近，等待手势" if scene.person else "已检测到手，等待手势"
        self.last_seen = now
        if scene.gesture_conflict:
            self._wait_for_one_person()
            return
        if (self.look and not self.responded and not self.look_cancelled
                and (scene.person or self.session.pose_started is not None)):
            self._look(inputs, now)
            if self.session.pose_started is not None and not self.session.tilted:
                return
        if self.blocked and inputs.has_range(now) and scene.gesture not in ("", "palm"):
            self.status = "请保持周围空旷，仍可抬头和招手"
            self.gesture = ""
            self.gesture_since = None
            return
        if scene.gesture in FORWARD:
            if self.unlocked_at is None:
                self.gesture = ""
                self.gesture_since = None
                self.status = ("前跳和前扑已锁定，长按 L2 一秒解锁" if self.settings.allow_forward
                               else "已识别前跳或前扑，仅预览")
                return
            if inputs.pad.keys == L2 or scene.stamp <= self.unlocked_at:
                self.gesture = ""
                self.gesture_since = None
                self.status = "前跳和前扑已解锁，松开 L2 后做手势"
                return
        if scene.gesture != self.gesture or self._changed_person(scene):
            self.forward_reason = ""
            self.gesture = scene.gesture
            self.gesture_since = scene.stamp
            self.gesture_box = scene.gesture_box
        if not self.gesture:
            self.responded = False
            return
        if self.responded:
            if self.forward_reason:
                self.status = self.forward_reason
            return
        forward = self.gesture in FORWARD
        if scene.stamp - self.gesture_since < 0.4:
            return
        if ACTIONS[self.gesture][0] in DANCES and not self.dance:
            self.status = "已识别舞蹈手势，舞蹈未启用"
            return
        if self.session.pose_started is not None:
            self.session.level()
            self.pending_gesture = (self.gesture, self.session.clock())
            self.status = "回正并确认测距" if forward or self.settings.gesture_clearance else "回正并确认姿态"
            return
        self.session.level()
        self._submit_gesture(self.gesture, inputs, now)

    def _confirm_gesture(self, inputs, now):
        gesture, since = self.pending_gesture
        scene = inputs.scene
        if scene.gesture_conflict:
            self._wait_for_one_person()
            return
        forward = gesture in FORWARD
        if forward and inputs.pad.keys == L2:
            self.status = "长按 L2 一秒重新锁定"
            return
        need_range = forward or self.settings.gesture_clearance
        if ((need_range and (not inputs.has_range(now) or inputs.range_stamp <= since))
                or inputs.sport_stamp <= since or scene.stamp <= since
                or (len(inputs.attitude) == 2 and abs(inputs.attitude[1]) > .05)):
            self.status = "回正并确认测距" if need_range else "回正并确认姿态"
            return
        self.pending_gesture = None
        # 手势在抬头时已确认。回正时手型变化或目标离开画面都不改指令。
        self._submit_gesture(gesture, inputs, now)

    def _submit_gesture(self, gesture, inputs, now):
        if self.blocked and gesture != "palm":
            self.gesture = ""
            self.gesture_since = None
            self.responded = True
            self.status = "请放下手后重试"
            return
        if gesture in FORWARD:
            if not self.settings.allow_forward or self.unlocked_at is None:
                self.status = "前跳和前扑已锁定，长按 L2 一秒解锁"
                return
            if not inputs.has_range(now) or inputs.within(self.settings.forward_distance):
                self.responded = True
                self.status = self.forward_reason = "前向动作未执行，前方距离不足或未知"
                return
            # 发送前消费本次解锁，回执延迟或超时也不能再次发出。
            self.unlocked_at = None
        self._perform(*ACTIONS[gesture], now)

    def _dance_tick(self, now):
        signal, requested, seconds = self.intro
        if signal is not None and not signal.done():
            if now - requested < 5:
                self.status = "等待舞曲开始，单按 R1 取消"
                return
            self.session.stop_action_audio()
            started = requested
        else:
            started = signal.result() if signal is not None else requested
        if now < (requested if started is None else started) + DANCES[self.action]:
            self.status = "舞曲前奏，单按 R1 取消"
            return
        self.intro = None
        self.session.action(self.action, play_audio=False)
        self.lock_until = now + seconds
        self.status = self.action

    def _perform(self, action, seconds, now):
        if action in DANCES and self.music:
            self.intro = (self.music(action), now, seconds)
        else:
            self.session.action(action)
            self.lock_until = now + seconds
        self.action = action
        self.fist_absent_since = None
        self.settled_since = None
        self.responded = True
        self.status = "等待舞曲开始，单按 R1 取消" if self.intro else action
