"""相同输入依次对比两套视觉后端。只读相机，绝不启动运动客户端。"""

import argparse
import json
import multiprocessing
import sys
import time
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "source"))
from hellogo2.control import ACTIONS
from hellogo2.vision import Detector, decode


def inputs(args):
    if args.images:
        paths = sorted(p for p in args.images.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
        if not paths:
            raise ValueError("没有找到 PNG 或 JPEG 文件")
        return [(p.stem.split("-")[0], p.read_bytes()) for p in paths[:args.frames]]
    from hellogo2.compat import configure_dds
    configure_dds()
    from unitree_sdk2py.core.channel import ChannelFactoryInitialize
    from unitree_sdk2py.go2.video.video_client import VideoClient
    ChannelFactoryInitialize(0, args.interface)
    client = VideoClient()
    client.SetTimeout(1.)
    client.Init()
    frames = []
    for _ in range(args.frames * 2):
        code, data = client.GetImageSample()
        if not code and data:
            try:
                decode(data)
            except ValueError:
                continue
            frames.append(("", bytes(data)))
            if len(frames) == args.frames:
                return frames
        time.sleep(.06)
    raise RuntimeError(f"相机只返回了 {len(frames)} 张有效图像")


def measure(args, backend, samples):
    import numpy as np
    device = args.device if backend == "torch" else "cpu"
    with ExitStack() as stack:
        detector = Detector(args.models, stack, backend=backend, device=device)
        frames = [(label, decode(data)) for label, data in samples]
        for i in range(3):
            detector.detect(frames[i % len(frames)][1], time.monotonic())
        times, yolo, guesses = [], [], []
        people = hands = conflicts = correct = labeled = 0
        for _ in range(args.rounds):
            for label, frame in frames:
                t = time.perf_counter()
                scene = detector.detect(frame, time.monotonic())
                times.append((time.perf_counter() - t) * 1000)
                yolo.append(scene.inference_ms)
                guesses.append(scene.gesture or "-")
                people += bool(scene.boxes)
                hands += bool(scene.hand_landmarks)
                conflicts += scene.gesture_conflict
                if label in ACTIONS:
                    labeled += 1
                    correct += scene.gesture == label
        return dict(backend=backend, device=detector.device, hardware=getattr(detector.net, "hardware", "CPU"),
                    frames=len(times), fps=round(1000 / mean(times), 2),
                    yolo_ms=round(mean(yolo), 2), total_ms=round(mean(times), 2),
                    p95_ms=round(float(np.percentile(times, 95)), 2),
                    people_frames=people, hands_frames=hands, conflicts=conflicts,
                    labeled=labeled, correct=correct, gestures=dict(Counter(guesses)))


def worker(conn, args, backend, samples):
    try:
        conn.send(measure(args, backend, samples))
    finally:
        conn.close()


def compare(args, samples):
    # 两套 MediaPipe 可能来自不同版本。每次只启动一个全新进程，避免导入缓存和资源竞争。
    ctx = multiprocessing.get_context("spawn")
    results = []
    for backend in ("opencv", "torch"):
        rx, tx = ctx.Pipe(duplex=False)
        process = ctx.Process(target=worker, args=(tx, args, backend, samples))
        process.start()
        tx.close()
        try:
            result = rx.recv()
        except EOFError:
            raise RuntimeError(f"{backend} 测试失败，请检查依赖和权重") from None
        finally:
            rx.close()
            process.join()
        if process.exitcode:
            raise RuntimeError(f"{backend} 退出码 {process.exitcode}")
        print(json.dumps(result, ensure_ascii=False), flush=True)
        results.append(result)
    print(f"Torch / OpenCV = {results[1]['fps'] / results[0]['fps']:.2f}x")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("interface", nargs="?", help="Go2 网卡，例如 eth0")
    parser.add_argument("--images", type=Path, help="离线图片目录。可用 palm-01.jpg 等名称标注手势")
    parser.add_argument("--frames", type=int, default=24)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--models", type=Path, default=ROOT / "models")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()
    if bool(args.interface) == bool(args.images) or min(args.frames, args.rounds) < 1:
        parser.error("指定网卡或 --images 目录中的一项，帧数和轮数应大于零")
    try:
        samples = inputs(args)
        digest = sha256()
        for _, data in samples:
            digest.update(data)
        print(f"样本 {len(samples)} 帧，SHA256 {digest.hexdigest()}，不含取帧、解码、预热和网页", flush=True)
        compare(args, samples)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
