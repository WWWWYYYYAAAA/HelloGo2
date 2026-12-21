#!/usr/bin/env bash
# 由 deploy.sh 在 PC2 上新建的临时目录里调用。
set -euo pipefail
stage=$PWD
root=$HOME/hellogo2-speaker
unit=hellogo2-speaker.service
units=$HOME/.config/systemd/user
[[ $stage == "$HOME"/.speaker-???????? && $EUID != 0 ]] || exit 2
[[ $1 =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ && $2 =~ ^([0-9]{1,2}|1[0-9]{2}|200)$ && $3 =~ ^([0-9]{1,2}|1[0-9]{2}|200)$ ]] || exit 2
[[ -d /sys/class/net/$1 ]] || { echo "PC2 上没有网卡 $1"; exit 1; }
command -v aplay >/dev/null && command -v amixer >/dev/null || { echo "请安装 alsa-utils"; exit 1; }
if [[ -e $root && ! -f $root/.pc2-speaker ]]; then
    echo "$root 已存在且不是本工具管理的目录，请先核对文件" >&2
    exit 1
fi

# 只共享已安装的 Cyclone DDS 及 Python 绑定，跳过用户 site-packages 和 .pth。
export CYCLONEDDS_HOME="$HOME/cyclonedds/install"
export LD_LIBRARY_PATH="$CYCLONEDDS_HOME/lib"
test -r "$CYCLONEDDS_HOME/lib/libddsc.so" || { echo "找不到 $CYCLONEDDS_HOME/lib/libddsc.so"; exit 1; }
dds=$(/usr/bin/python3 -c 'import cyclonedds; print(cyclonedds.__path__[0])')
ln -s "$dds" deps/cyclonedds
export PYTHONPATH="$stage/deps"
/usr/bin/python3 -B -S - <<'PY'
from unitree_sdk2py.core.channel import ChannelSubscriber
from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_
import numpy, sherpa_onnx
print("已加载 SDK2、Cyclone DDS、NumPy、sherpa-onnx")
PY
bash run.sh test --device null
loginctl --no-ask-password enable-linger "$(id -un)" || {
    echo "请在 PC2 上执行 sudo loginctl enable-linger $(id -un) 后重试" >&2
    exit 1
}
mkdir -p "$root" "$units"
touch "$root/.pc2-speaker"
if [[ -e $root/deps ]]; then mv "$root/deps" "$stage/previous-deps"; fi
mv deps "$root/deps"
cp -r tools models Audio "$root/"
install -m 755 run.sh "$root/run.sh"
printf 'INTERFACE=%s\nDOMAIN=0\nVOLUME=%s\nREADY_VOLUME=%s\n' "$1" "$2" "$3" > "$root/speaker.conf"
install -m 644 "$unit" "$units/$unit"
systemctl --user daemon-reload
systemctl --user enable "$unit"
systemctl --user restart "$unit"
for i in {1..25}; do
    id=$(systemctl --user show "$unit" -p InvocationID --value)
    if [[ -n $id ]] && journalctl "_SYSTEMD_INVOCATION_ID=$id" -o cat --no-pager | grep -q '正在监听'; then
        systemctl --user is-active "$unit"
        systemctl --user is-enabled "$unit"
        loginctl show-user "$(id -un)" -p Linger
        echo "PC2 音响已启动，配置文件为 $root/speaker.conf"
        cd "$HOME"
        rm -rf -- "$stage"
        exit 0
    fi
    sleep 1
done
systemctl --user status "$unit" --no-pager
echo "未能确认服务就绪，请检查上方日志" >&2
exit 1
