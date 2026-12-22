#!/usr/bin/env bash
# 为已有的系统 Python 添加第二套视觉依赖，不降级系统中已有的 MediaPipe。
set -euo pipefail
cd "$(dirname "$0")/.."
py=${PYTHON:-/usr/bin/python3}
export PYTHONPATH="$PWD/source${PYTHONPATH:+:$PYTHONPATH}"
export YOLO_AUTOINSTALL=false YOLO_OFFLINE=true MPLBACKEND=Agg
deps=$("$py" -c 'from hellogo2.backends import optional_packages; print(optional_packages())')
export PYTHONPATH="$deps:$PYTHONPATH"
pip_user() { "$py" -m pip install --user --disable-pip-version-check "$@"; }
pip_local() {
    "$py" -m pip install --disable-pip-version-check --only-binary=:all: --no-deps --target "$deps" "$@"
}

if ! "$py" -c 'import torch, torchvision' 2>/dev/null; then
    if [[ -e /etc/nv_tegra_release || -d /usr/local/cuda/targets/aarch64-linux ]]; then
        echo "Jetson 请先安装与本机 JetPack 匹配的 NVIDIA PyTorch 和 torchvision。" >&2
        exit 1
    fi
    if "$py" -c 'import sys;sys.exit(sys.version_info < (3,9))'; then
        pip_user 'torch==2.7.0' 'torchvision==0.22.0'
    else
        pip_user 'torch==2.4.1' 'torchvision==0.19.1'
    fi
fi
if ! "$py" -c 'from ultralytics import YOLO' 2>/dev/null; then
    # 复用机器上的 PyTorch，避免 pip 自动更换 Jetson 的 NVIDIA 版本。
    pip_user 'numpy>=1.24,<2' 'matplotlib>=3.3' 'pillow>=7.1' pyyaml requests scipy psutil
    pip_local 'ultralytics==8.3.228' 'ultralytics-thop==2.0.18' 'polars==1.8.2'
fi
if ! "$py" -c 'import mediapipe as mp; mp.solutions.hands.Hands' 2>/dev/null; then
    pip_user absl-py attrs flatbuffers 'sounddevice>=0.4.4'
    if "$py" -c 'import sys;sys.exit(sys.version_info < (3,9))'; then
        pip_local 'mediapipe==0.10.21' 'protobuf==4.25.8'
    else
        pip_local 'mediapipe==0.10.9' 'protobuf==3.20.3'
    fi
fi
"$py" scripts/download_models.py --backend torch
"$py" - <<'PY'
from contextlib import ExitStack
from pathlib import Path
import numpy as np
from hellogo2.vision import Detector
with ExitStack() as stack:
    detector = Detector(Path("models"), stack, backend="torch")
    detector.detect(np.zeros((360,640,3), dtype=np.uint8), 0)
    print("Ultralytics + PyTorch + MediaPipe Hands", detector.device, detector.net.hardware)
PY
