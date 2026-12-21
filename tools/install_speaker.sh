#!/usr/bin/env bash
# 在 PC2 上用普通用户运行。--print 只预览，不写入系统目录。
set -euo pipefail
cd "$(dirname "$0")/.."
interface=${1:-}
volume=75
if (( $# )); then shift; fi
if (( $# )) && [[ $1 != --print ]]; then volume=$1; shift; fi
if [[ ! $interface =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ || ! $volume =~ ^([0-9]{1,2}|1[0-9]{2}|200)$ ||
      $# -gt 1 || ( $# -eq 1 && $1 != --print ) ]]; then
    echo "用法：bash tools/install_speaker.sh 网卡 [音量 0-200] [--print]" >&2
    exit 2
fi
if [[ $EUID == 0 || $PWD == *$'\n'* || $PWD == *%* ]]; then
    echo "请用普通用户运行，项目路径不能含换行或百分号" >&2
    exit 1
fi

unit() {
    cat <<EOF
[Unit]
Description=HelloGo2 DDS speaker
Wants=network-online.target
After=network-online.target sound.target

[Service]
User=$(id -un)
SupplementaryGroups=audio
WorkingDirectory=$PWD
ExecStart=/bin/bash -c 'source third_party/env.sh && exec /usr/bin/python3 -u -m tools.speaker serve $interface --volume $volume'
Restart=on-failure
RestartSec=5
PrivateTmp=true
NoNewPrivileges=true
TimeoutStopSec=8

[Install]
WantedBy=multi-user.target
EOF
}
if [[ ${1:-} == --print ]]; then
    unit
    exit 0
fi

test -d "/sys/class/net/$interface" || { echo "网卡不存在，请用 ip -br addr 查看"; exit 1; }
if ! command -v amixer >/dev/null || ! command -v aplay >/dev/null ||
   ! command -v curl >/dev/null || ! command -v bzip2 >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y alsa-utils curl bzip2
fi
PYTHON=/usr/bin/python3 bash third_party/install.sh --basic
source third_party/env.sh
/usr/bin/python3 -m pip install --user --only-binary=:all: --disable-pip-version-check sherpa-onnx==1.12.40
if [[ ! -s models/vits-piper-en_US-lessac-medium/en_US-lessac-medium.onnx ]]; then
    bash tools/download_voice.sh en
fi
# 验证英文合成和 aplay，不占用或播放到真实声卡。
/usr/bin/python3 -m tools.speaker test --device null
file=$(mktemp)
trap 'rm -f "$file"' EXIT
unit > "$file"
sudo install -m 0644 "$file" /etc/systemd/system/hellogo2-speaker.service
sudo systemctl daemon-reload
sudo systemctl enable hellogo2-speaker.service
sudo systemctl restart hellogo2-speaker.service
systemctl --no-pager status hellogo2-speaker.service
