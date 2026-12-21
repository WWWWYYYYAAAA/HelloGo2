#!/usr/bin/env bash
# 在电脑上打包，只把音响所需的文件发到 PC2。PC2 无需联网。
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:-}
iface=${2:-eth0}
volume=${3:-75}
ready=${4:-85}
if [[ ! $target =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.@-]*$ ||
      ! $iface =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ ||
      ! $volume =~ ^([0-9]{1,2}|1[0-9]{2}|200)$ || ! $ready =~ ^([0-9]{1,2}|1[0-9]{2}|200)$ || $# -gt 4 ]]; then
    echo "用法：bash tools/pc2_speaker/deploy.sh unitree@192.168.123.102 eth0 75 85" >&2
    exit 2
fi

# 以目标机的架构和 Python 版本为准，不拷贝本机编译的动态库。
read -r arch py < <(ssh "$target" "/usr/bin/python3 -c 'import platform,sys; print(platform.machine(),sys.version_info.minor)'")
case "$arch:$py" in
    aarch64:8|aarch64:10|x86_64:8|x86_64:10) ;;
    *) echo "需要 ARM64 或 x86_64 的 Python 3.8 / 3.10，当前为 $arch 3.$py" >&2; exit 1 ;;
esac
echo "目标 $target，$arch Python 3.$py"
sdk=third_party/unitree_sdk2_python
if [[ ! -f $sdk/unitree_sdk2py/core/channel.py ]]; then
    git submodule update --init -- "$sdk"
fi
model=vits-piper-en_US-lessac-medium
if [[ ! -s models/$model/en_US-lessac-medium.onnx ]]; then bash tools/download_voice.sh en; fi

bundle=$(mktemp -d)
trap 'rm -rf -- "$bundle"' EXIT
mkdir -p "$bundle"/{tools,models,Audio}
cp tools/{__init__,speaker}.py "$bundle/tools/"
cp tools/pc2_speaker/{install.sh,run.sh,hellogo2-speaker.service} "$bundle/"
cp -r "models/$model" "$bundle/models/"
for clip in Hello baby_gowl_heart dance_music_23sec dance2_35sec; do
    if [[ -f Audio/$clip.wav ]]; then cp "Audio/$clip.wav" "$bundle/Audio/"; fi
done
/usr/bin/python3 -m pip install --disable-pip-version-check --no-compile --no-deps \
    --only-binary=:all: --platform "manylinux2014_$arch" --python-version "3.$py" \
    --implementation cp --abi "cp3$py" --target "$bundle/deps" \
    numpy==1.24.4 sherpa-onnx==1.12.40 sherpa-onnx-core==1.12.40 typing-extensions==4.13.2

# 从仓库固定的 SDK2 子模块中提取 DDS 通道和 String_ 定义。
mini=$bundle/deps/unitree_sdk2py
mkdir -p "$mini"/{core,utils,idl/std_msgs/msg/dds_}
cp "$sdk/LICENSE" "$mini/"
cp "$sdk"/unitree_sdk2py/core/{channel,channel_config}.py "$mini/core/"
cp "$sdk"/unitree_sdk2py/utils/{singleton,bqueue}.py "$mini/utils/"
cp "$sdk/unitree_sdk2py/idl/std_msgs/msg/dds_/_String_.py" "$mini/idl/std_msgs/msg/dds_/"
for dir in . core utils idl idl/std_msgs idl/std_msgs/msg; do
    touch "$mini/$dir/__init__.py"
done
echo 'from ._String_ import String_' > "$mini/idl/std_msgs/msg/dds_/__init__.py"
git -C "$sdk" rev-parse HEAD > "$mini/REVISION"

tar -C "$bundle" -czf - . | ssh "$target" "set -e
    stage=\$(mktemp -d \"\$HOME/.speaker-XXXXXXXX\")
    tar -C \"\$stage\" -xzmf -
    cd \"\$stage\"
    bash install.sh $iface $volume $ready"
