"""只读测试 Go2 前置相机和 YOLOv8n。运行 python3 scripts/vision_web.py eth0。"""

import argparse
import signal
import sys
import time
from contextlib import ExitStack, nullcontext
from pathlib import Path
from threading import Event

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "source"))
from hellogo2.control import Inputs
from hellogo2.backends import add_vision_options, check_vision_options
from hellogo2.compat import configure_dds
from hellogo2.dashboard import add_web_options, serve
from hellogo2.vision import Camera, Detector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", nargs="?", help="连接 Go2 的网卡名")
    parser.add_argument("--models", type=Path, default=ROOT / "models")
    add_web_options(parser)
    add_vision_options(parser)
    parser.add_argument("--check", action="store_true", help="只测试本地推理，无需机器人")
    args = parser.parse_args()
    check_vision_options(parser, args, yolo_only=True)
    if args.check:
        import numpy as np
        with ExitStack() as stack:
            detector = Detector(args.models, stack, yolo_only=True, backend=args.backend, device=args.device)
            result = detector.detect(np.zeros((360, 640, 3), dtype=np.uint8), 0)
            print(f"YOLOv8n {result.backend} / {result.device} 自检通过，单帧耗时 {result.inference_ms:.1f} ms")
        return
    if not args.interface:
        parser.error("请指定网卡，例如 python3 scripts/vision_web.py eth0")

    configure_dds()
    from unitree_sdk2py.core.channel import ChannelFactoryInitialize

    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    ChannelFactoryInitialize(0, args.interface)
    server = serve(args.host, args.port, args.interface, Inputs(), "vision") if args.web else nullcontext()
    with server as web:
        with Camera(args.models, web=args.web, yolo_only=True, backend=args.backend, device=args.device) as camera:
            last_print = 0
            while not stop.is_set():
                if camera.error:
                    raise RuntimeError(f"相机或 YOLO 推理失败，{camera.error}") from camera.error
                scene = camera.display_scene
                status = camera.warning or ("数据正常" if scene else "等待实时画面")
                if web:
                    web.latest = (Inputs(scene=scene), status, "只读", args.interface)
                elif time.monotonic() - last_print >= 0.5:
                    print(f"{status} | {camera.scene}", flush=True)
                    last_print = time.monotonic()
                stop.wait(0.03)


if __name__ == "__main__":
    main()
