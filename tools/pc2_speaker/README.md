# PC2 独立音响服务

在开发电脑运行一次部署脚本。PC2 只需已有的 Cyclone DDS、系统 Python、ALSA 和用户级 systemd。PC2 无需联网，也不用克隆 HelloGo2。支持 x86_64 和 ARM64 的 Ubuntu 20.04 / Python 3.8、Ubuntu 22.04 / Python 3.10。

## 从开发电脑安装

1. 确认可以用普通用户 SSH 登录。下面的 `eth0` 是 **PC2 上** 地址为 `192.168.123.102` 的网卡。
2. 在开发电脑进入 HelloGo2 仓库根目录。电脑需要 Git、SSH、tar、curl、bzip2 和 `/usr/bin/python3 -m pip`。首次下载 SDK2 子模块、英文模型和目标架构的 Python 包需要联网。
3. 执行以下命令。最后两个参数依次是开机音量和接入提示音量，范围 0 到 200。100% 以上由服务在播放中实时放大音频并进行峰值软限幅，硬件最高为 100%。插着音响时服务启动会先播放一次 85% 的英文就绪提示。

```bash
ssh unitree@192.168.123.102 'ip -br addr; cat /proc/asound/cards'
bash tools/pc2_speaker/deploy.sh unitree@192.168.123.102 eth0 75 85
```

脚本按 PC2 的 CPU 和 Python 版本打包，先在 PC2 静音合成英文自检，再安装并启用用户级服务。看到 `active`、`enabled`、`Linger=yes` 表示正在运行、已启用、无需登录即可启动。可再次执行同一命令更新驱动。更新会重写配置并替换驱动私有的 `deps/`。

不要同时运行仓库级的 `tools/install_speaker.sh` 和这个独立服务。两者订阅相同话题并使用同一声卡。

### PC2 依赖

- 系统命令为 `aplay`、`amixer` 和 `systemctl --user`。缺少前两项时在 PC2 执行 `sudo apt-get install alsa-utils`。
- 本安装方式复用 `~/cyclonedds/install/lib/libddsc.so` 以及 `/usr/bin/python3` 可导入的 `cyclonedds` 绑定。已验证的版本为 C 库 0.10.5、Python 绑定 0.10.2。若 PC2 缺少它们，先按 [DDS 安装说明](../../third_party/README.md) 准备，再确认库目录符合上述路径。
- 若系统拒绝当前用户启用 linger，在 PC2 上运行一次 `sudo loginctl enable-linger unitree`，再部署。
- 配置位于 `~/hellogo2-speaker/speaker.conf`。服务文件位于 `~/.config/systemd/user/hellogo2-speaker.service`。启动脚本通过系统 Python 的 `-S` 选项隔离其他项目，不加载用户安装的整套 Unitree SDK2。
- `deps/unitree_sdk2py/` 只保留 SDK2 的 `channel.py`、`channel_config.py`、`singleton.py`、`bqueue.py`、`_String_.py` 和必要的包入口、版本记录与许可证。没有运动、手柄、视频或其他机器人型号模块。
- 语音使用离线英文模型。开发电脑的 `Audio/` 中若有 [四个约定录音](../README.md#复用旧项目的录音)，会一并复制，缺少录音不影响英文朗读。中文模型默认不打包。

## 在 PC2 上配置

```bash
cd ~/hellogo2-speaker
cat speaker.conf
systemctl --user status hellogo2-speaker --no-pager
journalctl _SYSTEMD_USER_UNIT=hellogo2-speaker.service -f
```

| 配置项 | 默认值 | 含义 |
| --- | --- | --- |
| INTERFACE | eth0 | PC2 上连接 Go2 的网卡 |
| DOMAIN | 0 | 与发送端一致的 DDS 域 |
| VOLUME | 75 | 每次启动恢复的正常音量 |
| READY_VOLUME | 85 | 启动或重新插入音响时的提示音量 |

修改配置后运行 `systemctl --user restart hellogo2-speaker`。停止并取消自启用 `systemctl --user disable --now hellogo2-speaker`，恢复用 `systemctl --user enable --now hellogo2-speaker`。

### 热插拔

未接 MCP01 时服务继续接收 DDS 消息。音量命令会更新当前设置，离线期间的播放请求会被丢弃。服务空闲时每 0.5 秒检查 USB 地址，重新接入后用提示音量说一次 “Speaker connected. I'm ready.”，随后恢复最近一次设置的音量。正常音量为 0 时保持静音。若桌面音频服务在 USB 接入时占用声卡，驱动会在提示失败 5 秒后重试。提示表示本机已建立三个 DDS 订阅且能够播放，远端通信可用下面的命令另行验证。

## 从电脑发送

发送端需安装 [SDK2 和 Cyclone DDS](../../third_party/README.md)。在开发电脑的仓库根目录执行。下面根据实际路由选择**电脑端**网卡，不要求它也叫 eth0。

```bash
source third_party/env.sh
IFACE=$(ip -4 route get 192.168.123.102 | awk 'NR==1 {for(i=1;i<=NF;i++) if($i=="dev") print $(i+1)}')
echo "$IFACE"
python3 -m tools.speaker volume "$IFACE" 75
python3 -m tools.speaker say "$IFACE" "Hello, everyone!"
python3 -m tools.speaker play "$IFACE" Hello
```

[话题和 SDK2 示例](../README.md#在另一台电脑上发送)适用于独立服务。三个话题均使用 `String_`。音量 0 静音，正数恢复。请只在可信的机器狗网络使用。
