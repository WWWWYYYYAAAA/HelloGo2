"""Go2 SDK2 适配层。只有 SportSession 会发送高层运动请求。"""

import time
from dataclasses import replace
from threading import Lock

from .control import Inputs, Pad, ZERO


class Sensors:
    def __init__(self):
        self.lock = Lock()
        self.latest = Inputs()

    def on_pad(self, msg):
        with self.lock:
            old = self.latest.pad
            changes = old.changes + int(old.keys != msg.keys) if old else 0
            pad = Pad(time.monotonic(), msg.keys, msg.lx, msg.ly, msg.rx, msg.ry, changes)
            self.latest = replace(self.latest, pad=pad)

    def on_range(self, msg):
        with self.lock:
            self.latest = replace(self.latest, distance=msg.point.x, range_stamp=time.monotonic())

    def on_sport(self, msg):
        with self.lock:
            self.latest = replace(self.latest, error=msg.error_code, sport_stamp=time.monotonic(),
                                  mode=msg.mode, height=msg.body_height,
                                  velocity=(msg.velocity[0], msg.velocity[1], msg.yaw_speed))

    def snapshot(self, scene):
        with self.lock:
            return replace(self.latest, scene=scene)

    def subscribe(self, stack):
        from unitree_sdk2py.core.channel import ChannelSubscriber
        from unitree_sdk2py.idl.geometry_msgs.msg.dds_ import PointStamped_
        from unitree_sdk2py.idl.unitree_go.msg.dds_ import SportModeState_, WirelessController_

        for topic, kind, callback in [
            ("rt/wirelesscontroller", WirelessController_, self.on_pad),
            ("rt/utlidar/range_info", PointStamped_, self.on_range),
            ("rt/sportmodestate", SportModeState_, self.on_sport),
        ]:
            sub = ChannelSubscriber(topic, kind)
            sub.Init(callback)
            stack.callback(sub.Close)


class SportSession:
    def __init__(self, sport, clock=time.monotonic, audio=None):
        self.sport = sport
        self.clock = clock
        self.active = False
        self.tilted = False
        self.moving = False
        self.audio = audio
        self.command = "原厂手柄"

    def call(self, method, *args):
        code = getattr(self.sport, method)(*args)
        if code != 0:
            raise RuntimeError(f"{method}{args} 失败，SDK 返回码 {code}")

        self.command = method
        if method == "Move":
            self.command += " " + " / ".join(f"{v:+.2f}" for v in args)

    def acquire(self):
        # 超时也可能已在机器人端生效，调用前就登记恢复责任。
        self.active = True
        self.call("SwitchJoystick", False)
        self.call("StopMove")

    def release(self):
        if not self.active:
            return
        try:
            self.call("StopMove")
            self.moving = False
            self.level()
        finally:
            # 即使停车 RPC 失败，也尝试归还手柄。
            self.call("SwitchJoystick", True)
            self.active = False
            self.command = "原厂手柄"

    def move(self, velocity):
        if velocity != ZERO:
            self.call("Move", *velocity)
            self.moving = True
        elif self.moving:
            self.call("StopMove")
            self.moving = False

    def look_up(self):
        self.call("BalanceStand")
        self.tilted = True
        self.call("Euler", 0.0, -0.15, 0.0)

    def level(self):
        if self.tilted:
            self.call("Euler", 0.0, 0.0, 0.0)
            self.tilted = False

    def action(self, name):
        self.call(name)
        if self.audio:
            self.audio(name)


def connect_sport():
    from unitree_sdk2py.go2.sport.sport_client import SportClient

    sport = SportClient()
    sport.SetTimeout(0.25)
    sport.Init()
    return sport
