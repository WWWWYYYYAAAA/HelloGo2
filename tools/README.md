# 让 Go2 说英语

## 选择喇叭

`main.py` 和 `web_test.py` 默认使用 Go2 机身喇叭。两者的网页都能输入文字，点击 **Speak** 或按回车朗读。可以在 **Speaker** 下拉菜单中切换输出，随后的语音、录音和音量设置一起切换。切换只对本次运行生效。上次的音量值不会复制到另一台设备。

| 启动参数 | 输出 | 播放位置和依赖 |
| --- | --- | --- |
| `--speaker builtin`（默认） | Go2 机身，0–10 档 | 通过 SDK2 访问机身 AudioHub 和 VUI，无需外置喇叭驱动或额外服务 |
| `--speaker external` | 外置音响，0–200% | 本机或 PC2 上已运行的 DDS 音响服务 |

```bash
python3 scripts/web_test.py eth0
python3 scripts/main.py eth0 --speaker external
```

一次只启动一个脚本。网页切换不会启动、停止或安装外置服务。已安装 PC2 用户服务时，以下命令仅启动本次服务，不更改开机设置。

```bash
ssh unitree@192.168.123.102 'systemctl --user start hellogo2-speaker.service'
```

## Go2 机身喇叭

机身模式使用 Unitree SDK2 的 DDS 通道和 [AudioHub 临时播放协议](https://legion1581.github.io/unitree_webrtc_sdk/go2/audio-hub/)，不依赖 WebRTC 或 PC2 声卡。模式提示和网页朗读在运行脚本的电脑上合成。完整安装脚本会安装 sherpa-onnx 和英文模型。中文朗读另运行 `bash tools/download_voice.sh zh`。动作点播读取该电脑 `Audio/` 下的[四个 WAV 文件](#复用旧项目的录音)，无需语音模型。文件不随 Git 分发。播放器被占用或音频缺失时，程序提示失败，不自动改用另一台设备。

机身音量是设备的全局设置。打开网页时读取原值，拖动时才修改。默认在启动时将四段录音编码到本机内存。点播时通过 SDK2 以 256 KiB 分块临时发送，不写入机身音频库。切换输出或退出时会取消待播任务，并尝试退出正在使用的临时扩音模式。仅在连接一台 Go2 的可信网络中使用。

### 舞蹈时序和可选预存

默认启动即可使用快速临时播放。手势录音会打断机身喇叭上的网页试音，模式提示和测距提醒仍会播放。收到最后一块音频回执后开始计时，Dance1 在 3 秒后发出动作，Dance2 在 1 秒后发出。回执和实际出声之间可能有差异。使用外置音响时从 DDS 发布完成开始计时。音频失败时仍可执行动作。等待播放超过 5 秒时放弃录音。R1 在上传、前奏和动作期间均可取消。

**可选预存会将固定录音保存在 Go2 上。** 本机实测音频库点播有时不到一秒就停播，建议先用不控制运动的网页脚本测试。

```bash
python3 scripts/web_test.py eth0 --preload-audio
```

- 加上 `--preload-audio` 时，程序先读取 [AudioHub 音频库](https://legion1581.github.io/unitree_webrtc_sdk/go2/audio-hub/)。已有同名、同内容版本直接按 ID 点播，只上传缺少的文件。每次启动使用此参数即可复用，`main.py` 也支持。未加参数时直接使用快速临时传输。
- 仅处理 Hello、Heart、Dance1 和 Dance2。文件名带有内容摘要，录音变化后新旧版本可能同时保留。程序不删除已有录音，不保存网页输入或语音提示。请保留电脑上的 `Audio/` 原文件。
- 若检测到长录音开始后很快恢复空闲，会从头重新临时播放，本次运行后续也使用临时传输。此时可能先听到一小段开头。R1 取消时不会触发重播。点播失败或超时时不会立刻重复点播。

独立检查默认只读。第二条命令会播放一条低电平短句，试音前先确认周围允许外放。

```bash
python3 -m tools.builtin_speaker eth0
python3 -m tools.builtin_speaker eth0 --say "Hello, I am Go Two."
```

## 外置喇叭

以下命令仅用于外置喇叭。外置音响可接在运行 HelloGo2 的本机或 PC2 上，播放端通过独立 DDS 服务合成语音、播放 WAV 和调音量。该服务无需 ROS，不发送运动指令。

## 音响和控制程序在同一台电脑

已安装并启动音响服务时，直接运行 `python3 scripts/main.py eth0 --speaker external` 即可。把 `eth0` 换成连接 Go2 的网卡名。若手动启动服务，在本机另一个终端执行下列命令。MCP01 使用默认输出，桌面音响可加 `--sink @DEFAULT_SINK@`。

```bash
python3 -m tools.speaker serve eth0
```

发送和接收进程使用相同网卡、DDS 域及话题，无需填写 IP。默认域为 0。本机和 PC2 若同时订阅这三个话题，两端都会收到相同的指令。只想在本机试音时使用下方的回环测试，避免把指令发到机器人网络。

```bash
# 终端一
python3 -m tools.speaker serve lo --domain 88
# 终端二
python3 -m tools.speaker play lo Hello --domain 88
python3 -m tools.speaker volume lo 20 --domain 88
```

外置模式下，`main.py` 通过 `rt/hellogo2/speaker/play` 发送动作名称，音响服务按名称播放录音。模式提示使用 `rt/hellogo2/speaker/say`，网页滑块使用 `rt/hellogo2/speaker/volume`。显式传入 `--audio Audio/` 时，动作音效改从本机声卡输出，模式提示仍通过 DDS 发送。

## PC2 精简部署（推荐）

PC2 已有 Cyclone DDS 时，在开发电脑执行以下命令。只传输独立音响服务、精简的 SDK2 通道和语音所需文件。用户级服务无需登录即可启动，支持热插拔和 85% 音量的英文接入提示。详见[安装、配置和测试](pc2_speaker/README.md)。

```bash
bash tools/pc2_speaker/deploy.sh unitree@192.168.123.102 eth0 75 85
```

## 在 PC2 的完整仓库内安装系统服务

下面使用系统级服务。两种安装方式只选一种，以免重复播放。

x86_64 和 ARM64（aarch64）都用下面的安装命令。支持 Ubuntu 20.04 的系统 Python 3.8 和 Ubuntu 22.04 的系统 Python 3.10。在 PC2 上用普通用户进入含这些工具的 HelloGo2 仓库。首次安装需要联网，运行时可以离线。用 `ip -br addr` 找出连接 Go2 的网卡名，替换下面的 `eth0`。用 `aplay -l` 检查声卡列表中有无 `MCP01`。

```bash
bash tools/install_speaker.sh eth0 75
journalctl -u hellogo2-speaker -n 30 --no-pager
```

安装脚本调用 [SDK2 基础安装](../third_party/README.md)，为当前用户安装 sherpa-onnx 1.12.40，下载并校验[英文 Lessac 模型](https://k2-fsa.github.io/sherpa/onnx/tts/all/English/vits-piper-en_US-lessac-medium.html)。它先静音自检，再写入并启用 `hellogo2-speaker.service`。程序使用 `/usr/bin/python3` 和当前用户的依赖，无需虚拟环境。启动后看见“正在监听”再发送。网卡未就绪时服务会在启动失败后重试。未接音响时它会继续监听 DDS，等待 MCP01 接入。

- 开机音量默认 75%。想改变开机音量，替换安装命令最后的数值再运行。加上 `--print` 只预览服务文件。
- 用 `sudo systemctl restart hellogo2-speaker` 重启。用 `sudo systemctl disable --now hellogo2-speaker` 停止并关闭自启。
- 需要中文时，额外运行 `bash tools/download_voice.sh zh`。包含汉字的句子使用 [MeloTTS 中文模型](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html)，首次使用时加载。
- 语音模型和录音不随 Git 分发。可以从准备好的电脑拷贝 `models/vits-piper-en_US-lessac-medium/`、可选的 `models/vits-melo-tts-zh_en/` 和 `Audio/` 到 PC2 上同一相对路径。
- 两种架构可共用模型和录音。每台机器都要单独安装原生依赖，尤其是 ARM64 上的 Cyclone DDS Python 0.10.2 需要本机编译。不要从另一台机器拷贝 Python 环境、`third_party/cyclonedds/` 或 `third_party/env.sh`。

## 在另一台电脑上发送

从仓库根目录运行。发送端只需要 `bash third_party/install.sh --basic` 安装的依赖。这里的网卡名是发送端连接 Go2 的网卡，两台电脑的名字可以不同。

```bash
source third_party/env.sh
python3 -m tools.speaker volume eth0 20
python3 -m tools.speaker say eth0 "Hello! I'm your robot dog."
python3 -m tools.speaker play eth0 Hello
python3 -m tools.speaker volume eth0 0
```

在 `web_test.py` 或 `main.py` 的 Dashboard 里先选择外置喇叭，拖动音量滑块即可发送指令。进入和退出手势互动时，main.py 会在后台通过 DDS 发送英文提示，驾驶和测试脚本不会触发切换。

MCP01 的硬件音量最高为 100%。101–200% 会把硬件保持在上限，并在播放时对本服务的 16 位 PCM 音频施加 1.01–2 倍软件增益。峰值经过软限幅。实际响度取决于原录音，200% 不代表听起来响两倍。建议先用低音量测试。

调试用 20%，最后一条会静音。再次发送正数即可恢复。音量命令直接控制 MCP01 的两组硬件音量，播放中也能调节，会影响共用该声卡的程序。重启服务后恢复开机配置。发送成功表示匹配到了订阅端并已写入 DDS。播放结果看 PC2 的 `journalctl -fu hellogo2-speaker`。

| DDS 话题 | String_ 的 data 示例 | 功能 |
| --- | --- | --- |
| `rt/hellogo2/speaker/say` | `"Good morning!"` | 合成并朗读 1 到 120 个字符 |
| `rt/hellogo2/speaker/play` | `"Hello"` | 按名称点播 PC2 上的录音 |
| `rt/hellogo2/speaker/play` | `"StopClip"` | R1 取消动作录音及其排队请求，保留文字朗读和音量 |
| `rt/hellogo2/speaker/play` | `"StopDance"` | 舞曲沿用旧停止消息，新服务也会取消排队的动作录音 |
| `rt/hellogo2/speaker/volume` | `"20"` | 0 到 200 的整数字符串，0 静音 |

SDK2 默认域为 0。可在服务端和发送端同时指定 `--domain`。同域的设备都能向音响发消息，只在可信网络启动。两类播放请求按接收顺序逐条处理，最多等待 4 条，队满时丢弃新请求。音量单独处理。

已有 SDK2 程序可复用已经初始化的 DDS 通道，在循环外创建发布器。

```python
from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelPublisher
from unitree_sdk2py.idl.std_msgs.msg.dds_ import String_

ChannelFactoryInitialize(0, "eth0")  # 程序中已经初始化过就省略这行
speaker = ChannelPublisher("rt/hellogo2/speaker/say", String_)
speaker.Init()
try:
    if not speaker.Write(String_("Welcome to the robotics workshop!"), 3.0):
        print("发送失败，请检查 PC2 服务和网卡")
finally:
    speaker.Close()
```

## 复用旧项目的录音

在播放端（机身模式为运行主程序的电脑，外置模式为运行音响服务的电脑）把下列文件放到 `HelloGo2/Audio/`。旧项目与此仓库并排放置时可执行以下命令。

```bash
mkdir -p Audio
cp -n ../deploy_robot_1Dec/Audio/{Hello,baby_gowl_heart,dance_music_23sec,dance2_35sec}.wav Audio/
```

| 点播名称 | 文件 |
| --- | --- |
| Hello | Hello.wav |
| Heart | baby_gowl_heart.wav |
| Dance1 | dance_music_23sec.wav |
| Dance2 | dance2_35sec.wav |

只接受表里的名称。没有录音也能使用 `say`。原来的 `scripts/main.py --audio` 仍在运行脚本的电脑上播放本地音效。

## 本机静音检查

准备好语音库和模型后，用 `python3 -m tools.speaker test --device null` 先验证英文合成。要验证 DDS，开两个终端，分别运行下面两行。使用回环网卡和独立域，不接触机器狗，输出到 ALSA 空设备。

```bash
python3 -m tools.speaker serve lo --domain 88 --device null
python3 -m tools.speaker say lo "Hello, class!" --domain 88
```

- 实际试音时先关掉静音测试服务，再运行 `python3 -m tools.speaker serve lo --domain 88 --volume 20`。发同一句话即可。按 Ctrl+C 退出。退出后硬件音量保持最后设置的值。
- 如果桌面电脑提示声卡被占用，用 `pactl list short sinks` 查出 MCP01 名称，再给 `serve` 加 `--sink 完整输出名称`。此模式需要 `pulseaudio-utils`，只调整指定的桌面输出。自定义 `--device` 仅支持播放，避免误调其他声卡。
- 没有神经网络模型时，可以安装 `espeak-ng` 并给手动运行的 `serve` 或 `test` 加 `--basic`。这时使用轻量合成，音色更机械。

## 兼容性验证

| 运行环境 | 已验证 |
| --- | --- |
| x86_64，Ubuntu 22.04，Python 3.10 和另装的 Python 3.8 | 英文合成、SDK2 跨进程收发，MCP01 播放、静音、播放中调音量 |
| ARM64，QEMU + Ubuntu 20.04 用户空间，Python 3.8.2 | 英文 WAV 合成、与 x86_64 双向 DDS 通信、静音点播 |
| ARM64，QEMU + Ubuntu 22.04 用户空间，Python 3.10.4 | 同上 |

ARM64 测试使用交叉编译的 Cyclone DDS 0.10.5 和 0.10.2 Python 绑定。另在 Go2 PC2 的 Jetson Orin NX（ARM64、Ubuntu 20.04、Python 3.8.10）上验证了精简服务的 DDS 通信、MCP01 输出、调音量、热插拔和用户级服务启动。已检查自启和 linger 设置，未进行整机重启。
