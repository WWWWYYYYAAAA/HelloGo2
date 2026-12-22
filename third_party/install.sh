#!/usr/bin/env bash
# Ubuntu 20.04 / 22.04。使用系统 Python 和用户级包，无需激活环境。
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
root=$PWD
export PYTHONPATH="$root/source${PYTHONPATH:+:$PYTHONPATH}"
mode=${1:---full}
case "$mode" in
    --torch) exec bash third_party/install_torch.sh ;;
    --full|--basic|--dds-only|--yolo) ;;
    *) echo "用法：bash third_party/install.sh [--dds-only | --basic | --yolo | --torch | --full]"; exit 2 ;;
esac
py=${PYTHON:-/usr/bin/python3}
"$py" -c 'import sys; print(sys.executable, sys.version.split()[0]); assert sys.version_info >= (3,8) and sys.prefix == sys.base_prefix, "请使用系统 Python 3.8 或更新版本"'

# 按实际执行安装的 Python 选择目标，避免把另一台机器的编译结果当成本机库。
arch=$("$py" -c 'import platform, struct; print(platform.machine().lower() if struct.calcsize("P") == 8 else "32-bit")')
case "$arch" in
    x86_64|amd64) arch=x86_64 ;;
    aarch64|arm64) arch=aarch64 ;;
    *) echo "不支持的架构 $arch，请使用 64 位 x86_64 或 ARM64 系统及 Python。" >&2; exit 1 ;;
esac
echo "DDS 目标架构 $arch"

# 仅对缺失的 Ubuntu 软件包使用 apt，pip 和编译均以当前用户运行。
ensure_packages() {
    local pkg
    local -a missing=()
    for pkg in "$@"; do
        if [[ $(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || true) != "install ok installed" ]]; then
            missing+=("$pkg")
        fi
    done
    if (( ${#missing[@]} )); then
        local -a elevate=()
        if (( EUID != 0 )); then elevate=(sudo); fi
        "${elevate[@]}" apt-get update
        "${elevate[@]}" apt-get install -y "${missing[@]}"
    fi
}
ensure_packages git python3-pip
pip_install() { "$py" -m pip install --user --disable-pip-version-check "$@"; }
if ! "$py" -c 'import pip; assert int(pip.__version__.split(".")[0]) >= 22' 2>/dev/null; then
    pip_install 'pip>=22,<25.1'
fi

# 展开写成 "~/cyclonedds/install" 的路径，避免把波浪号当作普通字符。
dds="$root/third_party/cyclonedds"
target="$dds/$arch"
dds_ready() {
    local prefix=$1
    [[ -d "$prefix/bin" && -f "$prefix/include/dds/dds.h" && -f "$prefix/lib/libddsc.so" ]] || return 1
    grep -q 'DDS_VERSION "0\.10\.' "$prefix/include/dds/version.h" || return 1
    # 让目标解释器实际加载动态库，同时检查 ELF 架构和依赖是否匹配。
    "$py" - "$prefix/lib/libddsc.so" <<'PY'
import ctypes
import sys
try:
    ctypes.CDLL(sys.argv[1]).dds_create_participant
except (OSError, AttributeError) as error:
    print(f"跳过不兼容的 DDS 库 {sys.argv[1]} ({error})", file=sys.stderr)
    sys.exit(1)
PY
}
preferred=$("$py" -c 'import os; print(os.path.expanduser(os.getenv("CYCLONEDDS_HOME","")))')
prefix="$target/install"
for candidate in "$preferred" "$HOME/cyclonedds/install" "$dds/install"; do
    if [[ -n "$candidate" ]] && dds_ready "$candidate"; then
        prefix=$(realpath "$candidate")
        break
    fi
done
if ! dds_ready "$prefix"; then
    ensure_packages cmake build-essential python3-dev
    if [[ ! -d "$dds/src/.git" ]]; then
        git clone --depth 1 --branch 0.10.5 https://github.com/eclipse-cyclonedds/cyclonedds.git "$dds/src"
    fi
    [[ $(git -C "$dds/src" rev-parse HEAD) == 2cdd114cbd18340c606573b4cc8dc20cc161ec5a ]] ||
        { echo "Cyclone DDS 源码与固定版本不符，请检查 $dds/src"; exit 1; }
    cmake -S "$dds/src" -B "$target/build" -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_EXAMPLES=OFF -DBUILD_DDSPERF=OFF
    cmake --build "$target/build" --target install --parallel "${JOBS:-2}"
fi
dds_ready "$prefix" || { echo "未找到 Cyclone DDS 0.10.x 的头文件和动态库"; exit 1; }
{
    printf 'export CYCLONEDDS_HOME=%q\n' "$prefix"
    echo 'export CMAKE_PREFIX_PATH="$CYCLONEDDS_HOME${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"'
    echo 'export LD_LIBRARY_PATH="$CYCLONEDDS_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"'
} > third_party/env.sh
source third_party/env.sh
echo "Cyclone DDS 开发目录 $CYCLONEDDS_HOME"
check_binding() {
    "$py" - <<'PY'
from importlib.metadata import version
from cyclonedds import _clayer
from cyclonedds.internal import DDS
if version("cyclonedds") != "0.10.2":
    raise SystemExit("需要 cyclonedds==0.10.2")
print("Python 加载的 DDS 库", DDS._dll_handle._name)
PY
}
if ! check_binding 2>/dev/null; then
    ensure_packages python3-dev build-essential
    # 0.10.2 的 Linux ARM64 绑定需本机编译。禁止复用指向旧安装路径的缓存 wheel。
    options=(--no-cache-dir)
    if [[ "$arch" == aarch64 ]]; then options+=(--no-binary=cyclonedds); fi
    if "$py" -c 'from importlib.metadata import version; assert version("cyclonedds") == "0.10.2"' 2>/dev/null; then
        options+=(--force-reinstall --no-deps)
    fi
    LDFLAGS="${LDFLAGS:-} -Wl,-rpath,$prefix/lib" pip_install "${options[@]}" 'cyclonedds==0.10.2'
    check_binding
fi
if [[ "$mode" == --dds-only ]]; then exit 0; fi

ensure_packages libgl1 libglib2.0-0
sdk=third_party/unitree_sdk2_python
if [[ ! -f "$sdk/unitree_sdk2py/__init__.py" ]]; then
    git submodule update --init -- "$sdk"
fi
if ! "$py" -c 'import cv2, numpy; assert tuple(map(int, cv2.__version__.split(".")[:2])) >= (4,8)' 2>/dev/null; then
    opencv=opencv-python
    if [[ "$mode" == --full ]]; then opencv=opencv-contrib-python; fi
    pip_install 'numpy>=1.24,<2' "$opencv==4.11.0.86"
fi
"$py" - <<'PY'
from pathlib import Path
import site

# 当前用户只登记源码目录，不复制 SDK，也不覆盖系统安装。
user_site = Path(site.getusersitepackages())
user_site.mkdir(parents=True, exist_ok=True)
source = Path("third_party/unitree_sdk2_python").resolve()
entry = user_site / "hellogo2_sdk.pth"
if not entry.exists() or entry.read_text().strip() != str(source):
    entry.write_text(str(source) + "\n")
PY
"$py" - <<'PY'
from pathlib import Path
from hellogo2.compat import configure_dds
configure_dds()
import unitree_sdk2py
from unitree_sdk2py.go2.sport.sport_client import SportClient
from unitree_sdk2py.go2.video.video_client import VideoClient
path = Path(unitree_sdk2py.__file__).resolve().parent
if path != Path("third_party/unitree_sdk2_python/unitree_sdk2py").resolve():
    raise SystemExit(f"检测到更高优先级的 SDK {path}，请检查 PYTHONPATH 和用户安装的同名包。")
print("SDK2", path)
PY
if [[ "$mode" == --basic ]]; then exit 0; fi
if [[ "$mode" == --yolo ]]; then
    "$py" scripts/download_models.py --yolo-only --backend opencv
    "$py" scripts/vision_web.py --check --backend opencv
    exit 0
fi

if ! "$py" -c 'from hellogo2.compat import load_mediapipe; load_mediapipe().tasks.vision.GestureRecognizer' 2>/dev/null; then
    pip_install -r third_party/vision.txt
fi
"$py" scripts/download_models.py --backend opencv
bash third_party/install_torch.sh
# 机身音响使用 Go2 自带的 AudioHub，只需为本地英文合成准备模型。
if ! "$py" -c 'import sherpa_onnx' 2>/dev/null; then
    pip_install --only-binary=:all: 'sherpa-onnx==1.12.40'
fi
if [[ ! -s models/vits-piper-en_US-lessac-medium/en_US-lessac-medium.onnx ]]; then
    ensure_packages curl bzip2
    bash tools/download_voice.sh en
fi
"$py" - <<'PY'
from contextlib import ExitStack
from pathlib import Path
import numpy as np
from hellogo2.vision import Detector
with ExitStack() as stack:
    detector = Detector(Path("models"), stack, backend="opencv")
    detector.detect(np.zeros((360, 640, 3), dtype=np.uint8), 0)
print("自检通过。在仓库根目录运行 python3 scripts/web.py eth0，按实际情况替换网卡名。")
PY
