"""Go2 SDK2 适配层。只有 SportSession 会发送高层运动请求。"""

import math
import struct
import time
from dataclasses import replace
from threading import Lock

from .control import Inputs, L1, L2, R1, R2, Pad, ZERO

LOOK_PITCH = -0.78  # rad，与 deploy_robot_1Dec 的 Euler 请求一致


class Sensors:
    def __init__(self):
        self.lock = Lock()
        self.latest = Inputs()
        self.remote = None
        self.remote_tick = None
        self.require_remote = False
        self.last_other = -math.inf
        self.last_not_l2 = -math.inf
        self.last_r1 = -math.inf
        self.last_r2 = -math.inf

    def _record_keys(self, keys, now):
        # 两次控制循环之间可能已经按下并松开。单按不能覆盖混按记录。
        if keys == L2:
            return
        self.last_not_l2 = now
        if keys == R1:
            self.last_r1 = now
        elif keys == R2:
            self.last_r2 = now
        elif keys & ~L1:
            self.last_other = now

    def on_remote(self, msg):
        # 本机 Go2 关机时仍发布 LowState，但手柄字段全零，bit_flag 从 4 变为 36。
        data = bytes(msg.wireless_remote)
        tick = getattr(msg, "tick", None)
        flags = getattr(msg, "bit_flag", None)
        with self.lock:
            if flags in (4, 36):
                self.require_remote = True
            if (len(data) < 24 or data[:2] not in (b"UQ", b"\xfe\xef")
                    or (self.require_remote and flags != 4)):
                self.remote = None
                self.remote_tick = None
                if self.require_remote:
                    self.latest = replace(self.latest, pad=None)
                return
            if tick is not None and tick == self.remote_tick:
                return
            # 只接受前进的设备时钟。重启、倒序或丢帧过久后重新确认。
            linked = (flags == 4 and len(data) == 40 and data[:2] == b"UQ"
                      and tick is not None and self.remote_tick is not None
                      and 0 < (tick - self.remote_tick) % (1 << 32) <= 300)
            self.remote_tick = tick
            keys, lx, rx, ry, _, ly = struct.unpack_from("<H5f", data, 2)
            axes = (lx, ly, rx, ry)
            if not all(math.isfinite(x) and abs(x) <= 1 for x in axes):
                self.remote = None
                return
            now = time.monotonic()
            if linked:
                self._record_keys(keys, now)
            self.remote = Pad(now, keys, *axes, via_state=True,
                              linked=linked)

    def on_pad(self, msg):
        with self.lock:
            old = self.latest.pad
            changes = old.changes + int(old.keys != msg.keys) if old else 0
            now = time.monotonic()
            self._record_keys(msg.keys, now)
            pad = Pad(now, msg.keys, msg.lx, msg.ly, msg.rx, msg.ry, changes)
            self.latest = replace(self.latest, pad=pad)

    def on_range(self, msg):
        with self.lock:
            # 正无穷没有提供新距离。保留原时间戳，连续无回波仍会超时。
            if msg.point.x != math.inf:
                self.latest = replace(self.latest, distance=msg.point.x, range_stamp=time.monotonic())

    def on_sport(self, msg):
        with self.lock:
            self.latest = replace(self.latest, error=msg.error_code, sport_stamp=time.monotonic(),
                                  mode=msg.mode, height=msg.body_height,
                                  attitude=tuple(msg.imu_state.rpy[:2]),
                                  velocity=(msg.velocity[0], msg.velocity[1], msg.yaw_speed))

    def snapshot(self, scene):
        with self.lock:
            now = time.monotonic()
            direct, remote = self.latest.pad, self.remote
            if remote and now - remote.stamp > 0.30:
                remote = None
            if self.require_remote and not (remote and remote.linked):
                direct = None
            pad = direct
            if remote and (not direct or now - direct.stamp > 0.30):
                changes = direct.changes + int(direct.keys != remote.keys) if direct else 0
                pad = replace(remote, changes=changes)
            if pad:
                pad = replace(pad, last_other=self.last_other, last_r1=self.last_r1,
                              last_r2=self.last_r2, last_not_l2=self.last_not_l2)
            return replace(self.latest, scene=scene, pad=pad, remote=remote)

    def subscribe(self, stack):
        from unitree_sdk2py.core.channel import ChannelSubscriber
        from unitree_sdk2py.idl.geometry_msgs.msg.dds_ import PointStamped_
        from unitree_sdk2py.idl.unitree_go.msg.dds_ import LowState_, SportModeState_, WirelessController_

        for topic, kind, callback in [
            ("rt/wirelesscontroller", WirelessController_, self.on_pad),
            ("rt/lf/lowstate", LowState_, self.on_remote),
            ("rt/utlidar/range_info", PointStamped_, self.on_range),
            ("rt/sportmodestate", SportModeState_, self.on_sport),
        ]:
            sub = ChannelSubscriber(topic, kind)
            sub.Init(callback)
            stack.callback(sub.Close)


class SportSession:
    def __init__(self, sport, clock=time.monotonic, audio=None, *, action_client=None, worker=None,
                 stop_audio=None):
        self.sport = sport
        self.action_client = action_client if action_client is not None else sport
        self.worker = worker
        self.pending = None
        self.action_code = None
        self.clock = clock
        self.active = False
        self.pose_started = None
        self.pose_until = -math.inf
        self.tilted = False
        self.moving = False
        self.audio = audio
        self.stop_audio = stop_audio
        self.command = "原厂手柄"

    def call(self, method, *args, client=None):
        code = getattr(self.sport if client is None else client, method)(*args)
        if code != 0:
            raise RuntimeError(f"{method}{args} 失败，SDK 返回码 {code}")

        self.command = method
        if method == "Move":
            self.command += " " + " / ".join(f"{v:+.2f}" for v in args)

    def acquire(self):
        # 超时也可能已在机器人端生效，调用前就登记恢复责任。
        self.active = True
        self.call("SwitchJoystick", False)
        self.stop()

    def stop(self):
        self.call("StopMove")
        self.moving = False
        if self.pose_started is not None:
            self.pose_started = None
            self.pose_until = self.clock() + 0.5

    def stop_action_audio(self):
        if self.stop_audio:
            try:
                self.stop_audio()
            except Exception as exc:
                print(f"停止动作录音失败，{exc}", flush=True)

    def interrupt_action(self):
        # 先停动作录音。已派发的动作由机器人端处理 StopMove。
        if self.pending is not None and self.pending.cancel():
            self.pending = None
        self.stop_action_audio()
        code = self.sport.StopMove()
        self.command = "StopMove" if not code else f"StopMove (RPC {code})"
        if not code:
            self.moving = self.tilted = False
            if self.pose_started is not None:
                self.pose_started = None
                self.pose_until = self.clock() + 0.5
        return code

    def release(self):
        if not self.active:
            return
        try:
            try:
                self.level(leave_pose=False)
            finally:
                self.stop()
        finally:
            # 即使停车 RPC 失败，也尝试归还手柄。
            code = self.action_client.SwitchJoystick(True)
            if code == 3104:
                # 交还是真值设置，超时只补一次。不能把超时当作已交还。
                print("交还手柄超时 (3104)，再次请求交还", flush=True)
                code = self.sport.SwitchJoystick(True)
            if code != 0:
                raise RuntimeError(f"手柄交还未确认，SwitchJoystick(True) 返回 {code}，请检查原厂控制")
            self.active = False
            self.command = "原厂手柄"

    def move(self, velocity):
        if velocity != ZERO:
            self.call("Move", *velocity)
            self.moving = True
        elif self.moving:
            self.stop()

    def request_pose(self):
        # 此 Go2 在状态 100 下直接发送 Euler 返回成功，但机身不动。
        self.call("Move", *ZERO)
        code = self.sport.Pose(True)
        # 此机型回执约 230 ms，接近 RPC 超时。超时后只等新状态，不重发。
        if code not in (0, 3104):
            raise RuntimeError(f"Pose(True) 失败，SDK 返回码 {code}")
        self.command = "Pose" if code == 0 else "Pose (RPC 3104)"
        self.pose_started = self.clock()

    def look_up(self):
        # 与 deploy_robot_1Dec/cpp_vel_controller 一致，每轮先平衡站立再发姿态。
        self.call("BalanceStand")
        self.tilted = True  # 记录需要复位的目标，实际俯仰由 IMU 判断。
        self.call("Euler", 0.0, LOOK_PITCH, 0.0)

    def level(self, *, leave_pose=True):
        if self.tilted:
            self.call("Euler", 0.0, 0.0, 0.0)
            self.tilted = False
        if leave_pose and self.pose_started is not None:
            # 退出姿态控制，不调用 SwitchJoystick，不交还手柄。
            self.stop()

    def action_pending(self):
        if self.pending is None:
            return False
        if not self.pending.done():
            return True
        result, self.pending = self.pending, None
        code = result.result()
        self.action_code = code
        if code:
            # 超时不代表未执行。不得补发长动作，也不要因迟到的回执交还手柄。
            print(f"{self.action_name} 回执 {code}，不重复发送", flush=True)
        return False

    def action(self, name, *, play_audio=True):
        if self.pending is not None:
            raise RuntimeError("已有动作等待回执")
        self.action_code = None
        # 手柄面板上的 Love 对应 SDK2 的 Heart，保留原录音名。
        method = "Heart" if name == "Love" else name
        if play_audio and self.audio and method in ("Hello", "Heart", "Dance1", "Dance2"):
            self.audio(method)
        if self.worker is None:
            self.call(method)
            self.action_code = 0
        else:
            self.action_name = name
            self.pending = self.worker.submit(getattr(self.action_client, method))
        self.command = name


def connect_sport(timeout=0.25):
    from unitree_sdk2py.go2.sport.sport_api import SPORT_API_ID_STOPMOVE
    from unitree_sdk2py.go2.sport.sport_client import SportClient

    sport = SportClient()
    sport.SetTimeout(timeout)
    sport.Init()
    # 固定版本 SDK2 默认注册为 0。MCF 将 priority=1 的停车请求单独处理，
    # 避免普通 RPC 队列被等待舞蹈结束的请求占住。
    sport._RegistApi(SPORT_API_ID_STOPMOVE, 1)
    return sport
