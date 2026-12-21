"""测试 Go2 相机、手柄、状态和 PC2 音响。运行 python3 scripts/web_test.py eth0。"""

import argparse
import math
import signal
import struct
import sys
import time
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from threading import Event

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "source"), str(ROOT)]
from hellogo2.control import Pad
from hellogo2.dashboard import add_web_options, serve
from hellogo2.robot import Sensors
from hellogo2.vision import Camera
from tools import speaker


class DisplaySensors(Sensors):
    """只给测试页面补充手柄读数，不作为控制或无线连接状态的依据。"""

    remote = None

    def subscribe(self, stack):
        from unitree_sdk2py.core.channel import ChannelSubscriber
        from unitree_sdk2py.idl.unitree_go.msg.dds_ import LowState_

        super().subscribe(stack)
        subscriber = ChannelSubscriber("rt/lf/lowstate", LowState_)
        subscriber.Init(self.on_remote)
        stack.callback(subscriber.Close)

    def on_remote(self, msg):
        data = bytes(msg.wireless_remote)
        if len(data) < 24 or data[:2] not in (b"UQ", b"\xfe\xef"):
            return
        # SDK2 示例中的顺序为 keys、LX、RX、RY、L2、LY。
        keys, lx, rx, ry, _, ly = struct.unpack_from("<H5f", data, 2)
        if all(math.isfinite(x) and abs(x) <= 1 for x in (lx, ly, rx, ry)):
            self.remote = Pad(time.monotonic(), keys, lx, ly, rx, ry, via_state=True)

    def snapshot(self, scene):
        inputs = super().snapshot(scene)
        if inputs.pad and time.monotonic() - inputs.pad.stamp <= 0.30:
            return inputs
        return replace(inputs, pad=self.remote)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", help="连接 Go2 和 PC2 的网卡名")
    parser.add_argument("--domain", type=int, default=0, help="DDS 域，与 PC2 音响服务一致")
    add_web_options(parser)
    parser.add_argument("--models", type=Path, default=ROOT / "models")
    args = parser.parse_args()

    from unitree_sdk2py.core.channel import ChannelFactoryInitialize

    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    try:
        ChannelFactoryInitialize(args.domain, args.interface)
    except Exception as exc:
        parser.error(f"DDS 初始化失败，请检查网卡 {args.interface} 和域 {args.domain}。{exc}")

    # 独立于控制循环。手柄输入只显示在网页上，不接管原厂控制权。
    with ExitStack() as stack:
        sensors = DisplaySensors()
        sensors.subscribe(stack)
        web = None
        if args.web:
            web = stack.enter_context(serve(args.host, args.port, args.interface,
                                            sensors.snapshot(None), "test", speaker=speaker))
        camera = stack.enter_context(Camera(args.models, web=args.web, preview=True))
        last_print = 0
        print("测试模式不发送运动指令。手柄原厂功能仍然有效。", flush=True)
        while not stop.is_set():
            status = camera.warning or "testControllerNotice"
            if camera.error:
                status = f"视觉异常 {camera.error}"
            if web:
                web.latest = (sensors.snapshot(camera.display_scene), status, "只读监测", args.interface)
            elif time.monotonic() - last_print >= 0.5:
                data = sensors.snapshot(camera.scene)
                print(f"{camera.error or camera.warning or ''} {data.pad} | 前方 {data.distance:.2f} m"
                      f" | sport error={data.error} | {data.scene}", flush=True)
                last_print = time.monotonic()
            stop.wait(0.05)


if __name__ == "__main__":
    main()
