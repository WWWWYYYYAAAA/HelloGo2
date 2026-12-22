"""测试 Go2 相机、手柄、状态和 DDS 音响。运行 python3 scripts/web_test.py eth0。"""

import argparse
import signal
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from threading import Event

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "source"), str(ROOT)]
from hellogo2.audio import SpeakerOutput, add_speaker_option
from hellogo2.backends import add_vision_options, check_vision_options
from hellogo2.compat import configure_dds
from hellogo2.dashboard import add_web_options, serve
from hellogo2.robot import Sensors as DisplaySensors
from hellogo2.vision import Camera
from tools import speaker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", help="连接设备的网卡名，本机音响单测用 lo")
    parser.add_argument("--domain", type=int, default=0, help="DDS 域，与 DDS 音响服务一致")
    add_web_options(parser)
    add_vision_options(parser)
    add_speaker_option(parser)
    parser.add_argument("--models", type=Path, default=ROOT / "models")
    args = parser.parse_args()
    check_vision_options(parser, args, required=args.backend == "torch")
    if args.preload_audio and (not args.web or args.speaker_output != "builtin"):
        parser.error("--preload-audio 需要开启网页并选择机身扬声器")

    configure_dds()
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
            output = SpeakerOutput(speaker, args.speaker_output)
            stack.callback(output.close)
            output.prepare(args.preload_audio, stop)
            if stop.is_set():
                return
            web = stack.enter_context(serve(args.host, args.port, args.interface,
                                            sensors.snapshot(None), "test", speaker=output))
        camera = stack.enter_context(Camera(args.models, web=args.web, preview=True,
                                            backend=args.backend, device=args.device))
        last_print = 0
        print("测试模式不发送运动指令。手柄原厂功能仍然有效。", flush=True)
        while not stop.is_set():
            status = camera.warning or "testControllerNotice"
            if camera.error:
                parser.exit(1, f"视觉异常 {camera.error}\n")
            if web:
                web.latest = (sensors.snapshot(camera.display_scene), status, "只读监测", args.interface)
            elif time.monotonic() - last_print >= 0.5:
                data = sensors.snapshot(camera.scene)
                print(f"{camera.error or camera.warning or ''} {data.pad} | 前方 {data.distance:.2f} m"
                      f" | sport mode={data.mode} code={data.error} | {data.scene}", flush=True)
                last_print = time.monotonic()
            stop.wait(0.05)


if __name__ == "__main__":
    main()
