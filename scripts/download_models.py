"""下载并核对课堂使用的 YOLOv8n 和 MediaPipe 模型。"""

import argparse
import sys
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from hellogo2.backends import PT_DIGEST

MODELS = {
    "yolov8n.pt": (
        "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt",
        PT_DIGEST),
    "yolov8n.onnx": (
        "https://huggingface.co/inference4j/yolov8n/resolve/"
        "5037c8c176f2b1d1ffd704ac8f20573cda95a638/model.onnx",
        "65158dad735be799c2466fa15e260c09558080bd530b42a8d0c3d1b419afd8b5"),
    "gesture_recognizer.task": (
        "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/"
        "gesture_recognizer/float16/1/gesture_recognizer.task",
        "97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482"),
}


def prepare(directory=Path(__file__).resolve().parents[1] / "models", *, yolo_only=False, backend="both"):
    directory.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in MODELS.items():
        source = "torch" if name == "yolov8n.pt" else "opencv"
        if backend not in ("both", source):
            continue
        if yolo_only and not name.startswith("yolov8n."):
            continue
        path = directory / Path(name).name
        if not path.exists() or sha256(path.read_bytes()).hexdigest() != digest:
            print("下载", path)
            with urlopen(url, timeout=60) as response:
                data = response.read()
            if sha256(data).hexdigest() != digest:
                raise ValueError(f"{path} 校验失败")
            path.write_bytes(data)
        print("已验证", path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yolo-only", action="store_true", help="仅下载 YOLOv8n")
    parser.add_argument("--backend", choices=("both", "torch", "opencv"), default="both")
    args = parser.parse_args()
    prepare(yolo_only=args.yolo_only, backend=args.backend)
