"""默认的 Ultralytics / PyTorch 和 MediaPipe Hands 推理路径。"""

import math
import os
import platform
import sys
from hashlib import sha256
from pathlib import Path

# deploy_robot_1Dec 与 Ultralytics 发布的 YOLOv8n 权重。只加载已知的 PyTorch 文件。
PT_DIGEST = "f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36"


def add_vision_options(parser):
    parser.add_argument("--backend", choices=("torch", "opencv"), default="torch",
                        help="默认 torch 使用 Ultralytics + PyTorch 和 MediaPipe Hands，opencv 使用 ONNX 和 Gesture Recognizer")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto",
                        help="torch 推理设备，默认优先 CUDA")


def check_vision_options(parser, args, *, required=True, yolo_only=False):
    if args.backend == "opencv" and args.device == "cuda":
        parser.error("--device cuda 需要 --backend torch")
    if args.backend == "torch":
        if required and not (args.models / "yolov8n.pt").is_file():
            parser.error("缺少 yolov8n.pt，请运行 bash third_party/install.sh --torch")
    elif required:
        files = ["yolov8n.onnx"]
        if not yolo_only:
            files.append("gesture_recognizer.task")
        if any(not (args.models / name).is_file() for name in files):
            parser.error("缺少视觉模型，请先运行 python3 scripts/download_models.py")


def optional_packages():
    tag = "{}-{}.{}".format(platform.machine(), *sys.version_info[:2])
    return Path(__file__).resolve().parents[2] / "third_party" / "torch_deps" / tag


class TorchYolo:
    def __init__(self, path, device):
        if sha256(path.read_bytes()).hexdigest() != PT_DIGEST:
            raise ValueError("yolov8n.pt 校验失败，请使用参考工程的 YOLOv8n 权重")
        packages = optional_packages()
        if packages.is_dir() and str(packages) not in sys.path:
            sys.path.insert(0, str(packages))
        os.environ.setdefault("YOLO_OFFLINE", "true")
        os.environ.setdefault("YOLO_AUTOINSTALL", "false")
        try:
            import torch
            from ultralytics import YOLO
        except ImportError as exc:
            raise RuntimeError(f"请运行 bash third_party/install.sh --torch，{exc}") from exc
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA 不可用，请检查 PyTorch 或指定 --device cpu")
        self.torch = torch
        # PC2 的多线程 OpenBLAS 在 CPU 上融合 Conv/BN 会产生 NaN。
        # 必须先把原始权重移到目标设备，ARM CPU 模式保留未融合的模型。
        def load():
            return YOLO(str(path), task="detect").model.float().eval().to(device)

        self.model = load()
        self.device = str(next(self.model.parameters()).device)
        self.hardware = torch.cuda.get_device_name(0) if device == "cuda" else "CPU"
        fuse = device == "cuda" or platform.machine().lower() not in ("arm64", "aarch64")
        if fuse:
            self.model = self.model.fuse(verbose=False)
        import numpy as np
        probe = np.zeros((1, 3, 640, 640), dtype=np.float32)
        try:
            self.forward(probe)
        except FloatingPointError:
            if not fuse:
                raise
            # fuse 会原地修改权重，必须从磁盘重新读取原始模型。
            print("YOLO 融合模型自检失败，重新加载未融合权重", flush=True)
            self.model = load()
            self.forward(probe)

    def forward(self, blob):
        with self.torch.inference_mode():
            output = self.model(self.torch.from_numpy(blob).to(self.device))[0]
            if tuple(output.shape) != (1, 84, 8400):
                raise RuntimeError(f"YOLOv8n 输出形状不符，{tuple(output.shape)}")
            # 拷回 CPU 后再统计耗时，包括 CUDA 完成计算所花时间。
            values = output.cpu().numpy()
            import numpy as np
            if not np.isfinite(values).all():
                raise FloatingPointError("YOLOv8n 输出含 NaN 或 Inf，无法判断是否有人")
            return values


def hand_label(points, width, height):
    """通过掌长、各指关节和指尖的相对位置分类，返回现有双手规则使用的标签。"""
    if len(points) != 21:
        return ""
    xy = [(p.x * width, p.y * height) for p in points]
    if not all(math.isfinite(v) for pair in xy for v in pair):
        return ""

    def distance(i, j):
        return math.dist(xy[i], xy[j])

    palm = distance(0, 9)
    if palm < 1:
        return ""

    def extended(tip):
        return (distance(0, tip) > distance(0, tip - 2) + .18 * palm
                and distance(tip, tip - 3) > 1.35 * distance(tip - 2, tip - 3))

    fingers = tuple(extended(i) for i in (8, 12, 16, 20))
    y = [pt[1] for pt in xy]
    if fingers == (False, False, False, False):
        dy = y[5] - y[4]
        if abs(dy) > .48 * palm and abs(y[3] - y[4]) > .16 * palm:
            return "Thumb_Up" if dy > 0 else "Thumb_Down"
        return "Closed_Fist" if distance(4, 5) < .8 * palm else ""
    if y[0] - y[9] < .25 * palm:
        return ""
    if all(fingers):
        return "Open_Palm"
    if fingers == (True, True, False, False) and distance(8, 12) > .33 * palm:
        return "Victory"
    if fingers == (True, False, False, False) and y[6] - y[8] > .2 * palm:
        return "Pointing_Up"
    return ""


class LegacyHands:
    def __init__(self, stack):
        from .compat import load_mediapipe

        mp = load_mediapipe()
        if not hasattr(mp, "solutions"):
            raise RuntimeError("当前 MediaPipe 没有 Hands，请运行 bash third_party/install.sh --torch")
        self.tracker = stack.enter_context(mp.solutions.hands.Hands(
            static_image_mode=False, max_num_hands=2, min_detection_confidence=.3,
            min_tracking_confidence=.3))
        self.static = stack.enter_context(mp.solutions.hands.Hands(
            static_image_mode=True, max_num_hands=3, min_detection_confidence=.3))
        self.previous = None

    def recognize(self, rgb, box):
        # 只有单人、连续且相近的人体框使用跟踪。多人和全帧回退不能共享上一人的状态。
        if box is None:
            model = self.static
        else:
            if self.previous is not None:
                x, y, w, h = self.previous
                a, b, c, d = box
                overlap = max(0, min(x+w, a+c)-max(x, a)) * max(0, min(y+h, b+d)-max(y, b))
                if overlap < .5 * max(w*h, c*d):
                    self.tracker.reset()
            model = self.tracker
        if self.previous is not None and box is None:
            self.tracker.reset()
        self.previous = box
        result = model.process(rgb)
        hands = [h.landmark for h in result.multi_hand_landmarks or ()]
        return hands, [hand_label(hand, rgb.shape[1], rgb.shape[0]) for hand in hands]
