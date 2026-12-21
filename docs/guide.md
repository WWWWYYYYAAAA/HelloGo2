# 实机指南

## 连接前

- 示例面向可用 SDK2 高层服务的 Go2 和双摇杆手柄。保持原厂运动服务开启。不要同时运行其他控制器、App 动作或另一个 HelloGo2 控制进程。
- 按[官方网络说明](https://support.unitree.com/home/en/developer/Quick_start)连接一台机器狗，用 `ip -br addr` 查看网卡名。先按[手柄说明书](https://static.generation-robots.com/media/Go2-Handheld-Remote-Control.pdf)检查原厂控制与紧急处置方式。操作人应能独立停止机器人。
- 在隔离场地由成人测试。先让 Go2 站稳，保持人与机器狗有足够间距。不要让学生围在机器人旁试动作。程序不会自动站起、趴下、进入阻尼或做倒立。
- 用 `python3 scripts/controller.py eth0` 核对 L1 为 `0x0002`。运行 `python3 scripts/monitor.py eth0 --vision` 检查摇杆方向、回中值、测距和相机。只读脚本不会禁止原厂动作。确认 `rt/utlidar/range_info` 的 `point.x` 与前方已知距离相符后再测试控制。

## 控制权和按键

1. `python3 scripts/main.py eth0` 开启原地互动。另一个选择是 `python3 scripts/drive.py eth0` 低速驾驶。两者默认开启网页，不用另开测试程序。如果已有测试程序占用 8080，先按 Ctrl+C 退出它。
2. 等待「原厂手动」提示。回中后只按住 L1 一秒，看到接管完成再操作。程序通过 [SportClient](https://github.com/unitreerobotics/unitree_sdk2_python/blob/814556d15970dd2ecf1c9984e845ca02ab07e206/unitree_sdk2py/go2/sport/sport_client.py) 请求 `SwitchJoystick(False)`，停车，并等待新的手柄数据。若独立手柄话题暂停，原地互动可用经确认的手柄状态帧读取松手和退出。驾驶仍需连续的独立手柄数据。不能假定接管期间原厂组合键仍然生效。
3. **手势互动（main.py）** 单独长按 L1 一秒，接管后可松手。松开后再单独长按 L1 一秒才会请求退出。短按不退出，持续按住也不会来回切换。空闲时单独推杆会立即交给原厂手动，偏转量可能马上生效，原厂控制不受本程序的限速约束。松开所有键，摇杆回中且站稳 0.5 秒后自动恢复互动，无需重新按 L1。执行手势动作期间推杆不切换控制权，动作结束后先回中再操作。**松开首次长按的 L1 不会停止已加载的轨迹**。临时手动后只恢复手势，不自动恢复行走轨迹。混按、手柄失联或运动异常会中断互动，恢复后需重新长按。
4. **驾驶（drive.py）** 持续按住 L1。左摇杆控制前后和横移，右摇杆左右控制转向。限速 0.25 m/s、0.6 rad/s，只约束本程序的速度指令。先回中，再松开 L1 请求停车。原厂 L2+A、L2+B 已有用途，L1 加其他按键也可能触发原厂动作。
5. 驾驶模式下松开 L1 时若摇杆偏转，先请求停车，等待回中再交还。异常退出、Ctrl+C、SIGTERM 时程序会尽力发送 `StopMove()` 并恢复 `SwitchJoystick(True)`。确认手柄已恢复后再靠近。强制终止、断电、链路中断时无法保证恢复。
6. `python3 scripts/main.py eth0` 默认通过机身喇叭播报英文 “Gesture mode on” 和 “Gesture mode off”。Dashboard 的 Speaker 可切换喇叭和调音量。音响未连接、静音或有其他音频排队时，提示可能缺失或延迟。网页关闭不影响控制程序。
7. 语音反映程序模式，不确认动作实际完成。SDK 的 `Move` 不等执行回复，`StopMove` 不保证打断正在执行的招手、比心或舞蹈。软件停车不能替代独立的紧急停止措施。

手柄超过 0.30 秒、运动状态超过 0.50 秒没有更新会取消接管，恢复后需重新回中并长按 L1。原地互动可在测距暂缺时切换模式。驾驶和移动轨迹要求前方测距有效且不超过 0.50 秒。互动中短时缺少测距或画面过期（0.75 秒）会暂停新动作，保留互动模式。这里只检查前方距离，无法防护侧面、后方、台阶或一切障碍物。DDS 时间戳按本机收包时间计，若固件持续重发失联前的手柄数据，程序无法识别无线失联。

### 看到等待或退出提示时

- **手柄**。部分 Go2 在松手约半秒后停止发布 `rt/wirelesscontroller`。程序也会按 [SDK2 手柄示例](https://github.com/unitreerobotics/unitree_sdk2_python/blob/814556d15970dd2ecf1c9984e845ca02ab07e206/example/wireless_controller/wireless_controller.py) 读取 `rt/lf/lowstate`。本机实测手柄开启时 `bit_flag=4`、40 字节手柄数据以 `55 51` 开头，关闭时变为 36 且数据清零。程序还检查设备时钟持续前进。网页的 Controller state 表示这一路数据已确认。首次长按必须由独立话题确认，单靠状态帧不能接管。其他固件的标记可能不同。
- **运动状态**。本机站立时观察到 `mode=0`、`error_code=100` 或 `1013`。程序保留原始数值，结合已确认的手柄、机身高度 0.20–0.45 m、有效的姿态读数判断。首次接管和驾驶时要求横滚和俯仰绝对值不超过 0.5 rad，接管前还要求静止。已进入手势互动后，角度大小不会触发交还手柄。已请求移动或招手时才分别兼容 1005 或 1006。坐下动作执行期间额外识别 1007。参见[第三方 MCF 状态资料](https://legion1581.github.io/unitree_webrtc_sdk/go2/sport/)。这些值不能作为所有固件通用的健康判断。若显示未就绪，先核对机器人实际姿态及 App 告警。
- **抬头和回正**。进入互动后检测到近处有人即可抬头，无需先做手势。本机在状态 100 下直接发送 Euler 曾返回成功但机身没有抬起。新版在状态 100 或 1013 下通过 [SDK2 Pose](https://github.com/unitreerobotics/unitree_sdk2_python/blob/814556d15970dd2ecf1c9984e845ca02ab07e206/unitree_sdk2py/go2/sport/sport_client.py) 请求姿态模式，先发零速 `Move(0, 0, 0)` 再进入姿态模式。收到新状态 1091 后按 `deploy_robot_1Dec/cpp_vel_controller` 的 50 Hz 目标频率，每轮调用 `BalanceStand()` 和 `Euler(0, -0.78, 0)`。单次发送在本机实测约一秒后失效。该请求约为 −44.7°，超出[第三方 Go2 接口资料](https://legion1581.github.io/unitree_webrtc_sdk/go2/sport/)列出的 ±0.75 rad 范围。固件可能限幅或拒绝请求。请先确认所用固件支持该值，未确认时可用 `--no-look` 关闭抬头。看板显示 IMU 实测角度。若未进入姿态模式或角度未得到确认，程序停止本次抬头尝试，继续识别手势。本机进入 1091 后会暂停发布前方距离，此时看板显示横线，原地保持姿态并继续识别手势。识别到手势后先回正，再用新画面和新测距确认人仍在场，无需在镜头回正后重做同一个手势。超时或手势冲突则丢弃这次请求。抬头后，即使人体框变小，也会保持抬头。只有连续 2 秒画面中没有人时才自动回正。期间重新检测到人会清零计时，回正后仍处于手势模式。人再次进入画面可重新触发抬头。正常退出需松开后再次单独长按 L1 一秒。
- **动作回执**。手势动作由独立的 SDK2 客户端等待回复，超时为 10 秒。动作期间保留手柄和状态监测，不重复发动作。交还手柄也使用 10 秒超时。若出现 `SwitchJoystick(True) 3104`，表示未收到回执，先确认原厂控制已恢复。
- **前方距离**。正无穷表示本帧没有可用距离，沿用最近一次有限值，超过 0.50 秒没有更新便不再使用这个距离。前方有效距离不超过 0.40 m 时，仍可进入或保持手势互动。音响会播报 “Please keep the area clear.”。同一次遮挡只提醒一次。**抬头和招手仍可触发，人与物品要避开前腿。** 连续超过 0.40 m 满一秒后才允许执行其他手势动作。行走轨迹遇到近障时会请求停车，清场后退出并重新进入互动才能重新启动轨迹。驾驶模式仍需清场并重新接管。

## 互动和轨迹

YOLOv8n 筛选置信度至少 50% 的人。框宽超过画面 30% 且高超过 50% 时判为靠近，并暂停轨迹。抬头后取景会改变，单人仍在画面里时，框宽超过 20% 且高超过 40% 即可维持靠近判定。连续 3 秒没有目标后恢复初始门槛。只有一个近距离目标时，MediaPipe 才分析手势。大小阈值是图像估计，可能误判。持续约 0.4 秒后触发，移开手再做下一次。人离开约 3 秒后可继续轨迹。

用 `python3 scripts/web.py eth0` 先练手势。点击前置相机上方的 **MediaPipe** 可切换骨架显示，薄荷绿线连接关节，黄色圆点标出指尖。每只手有 21 个点。即使手型还没匹配动作，也能看到骨架。开关仅影响显示。只有 YOLO 的 `vision_web.py` 不加载手势模型。

![九种动作对应的手势图示](gestures.png)

| 动作 | 手势 | SDK2 请求 | main.py 默认 |
| --- | --- | --- | --- |
| 伸懒腰 Stretch | 双掌张开，向两侧分开 | `Stretch()` | 开 |
| 握手 Shake Hands | 一手张掌，掌心向前 | `Hello()` 抬爪招手 | 开 |
| Love | 双手拇指和食指围成心形 | `Heart()` | 开 |
| 作揖问好 Greet | 双拳并排举在胸前 | `Scrape()` | 开 |
| 前跳 Jump Forward | 双手分开，两个拇指朝上 | `FrontJump()` | 只预览 |
| 坐下 Sit Down | 像握着零食一样举起单拳 | `Sit()` | 开 |
| 前扑 Pounce | 双手分开，两个拇指朝下 | `FrontPounce()` | 只预览 |
| 舞蹈一 Dance 1 | 单手比 V | `Dance1()` | 开 |
| 舞蹈二 Dance 2 | 双手食指同时向上 | `Dance2()` | 开 |

- 这是课堂手势与 [Go2 SDK2 高层动作](https://github.com/unitreerobotics/unitree_sdk2_python/blob/814556d15970dd2ecf1c9984e845ca02ab07e206/unitree_sdk2py/go2/sport/sport_client.py) 的对应关系。SDK 没有单独的握手方法，使用抬爪招手示意握手。请勿抓握机器狗的腿。Love 沿用 Heart 的录音。新增动作没有配套录音也可执行。
- 双手动作请同时举起，两手都留在蓝框中。只看到一只手时可能被识别为单手指令。坐下请求结束后程序交还手柄，由操作人确认并恢复站姿，不会自动起立或继续轨迹。
- **课堂保持前跳、前扑关闭。** `--allow-forward` 仅供成人在隔离场地核对固件和动作后选用。双拇指手势需持续 1.2 秒，回正后仍需同一手势。仅当画面只检测到一个人且人体框完全在左侧或右侧 35% 区域内、前方有效测距超过 3 米、机身静止且横滚和俯仰均不超过 0.05 弧度时才允许请求。以上是程序筛选条件，不能保证前方和落点无人或无障碍。不同固件的前扑动作可能不同，参见[运动接口说明](https://legion1581.github.io/unitree_webrtc_sdk/go2/sport/)。
- `python3 scripts/main.py eth0 --trajectory examples/step.csv` 会**反复**前进一秒并暂停两秒。CSV 依次为前进速度、左移速度、转向角速度和秒数。表头使用 `vx,vy,wz,time` 或 `vx,vy,wz,duration`。默认原地，参考 [stand.csv](../examples/stand.csv)。
- `main.py` 默认在行人靠近时抬头，并允许手势触发舞蹈。确认固件支持并预留足够空间后再进入互动。加 `--no-look` 关闭抬头，加 `--no-dance` 关闭舞蹈，两项可组合。原项目的手势倒立未开放。
- 默认使用机身喇叭，动作录音从运行脚本的电脑的 `Audio/` 读取。使用 `--speaker external` 或网页下拉框可改用外置喇叭，录音改由音响服务读取。显式指定 `--audio 路径` 时改为播放本机 16 位 PCM 音效，文件名为 `Hello.wav`、`baby_gowl_heart.wav`、`dance_music_23sec.wav` 和 `dance2_35sec.wav`。使用运行脚本的电脑默认音频设备，需要 PortAudio（`sudo apt install libportaudio2`），不修改系统音量。

## 网页和数据

`main.py`、`drive.py`、`monitor.py`、`web.py`、`vision_web.py` 和 `web_test.py` 默认提供网页。使用 `--headless` 只在终端运行。此选项不会关闭手势互动所需的视觉推理或改变动作开关。旧命令中的 `--web`、`--look` 和 `--dance` 仍可使用。

网页默认英文。在右上角选择简体中文、繁體中文或 English。监控、交互指南和相机测试页会按所选语言显示。偏好保存在当前浏览器的本地存储中，按键名和 SDK 指令名保留原样。

### 综合设备测试

在 HelloGo2 根目录运行 `python3 scripts/web_test.py eth0`，再打开 [Dashboard](http://127.0.0.1:8080/)。把 eth0 换成连接 Go2 的网卡。可用 `ip route get 192.168.123.102` 查看默认 PC2 地址对应的 dev 字段。若 8080 已被占用，可指定 `--port 8082`。切换程序前先用 Ctrl+C 退出旧程序。

- 页面显示相机、行人检测、手势、手柄和机器人状态。缺少手势模型时保留 YOLO，YOLO 也不可用时只显示视频。相机坏帧时网页保留上一张有效画面并标注 Last frame，收到新画面后自动恢复。旧图像不会传给控制器。缺少测距时显示横线。
- 测试脚本不创建运动客户端，不会接管或禁用手柄。原厂手柄仍可直接操纵机器人。测试页可显示从 `rt/lf/lowstate` 读取的手柄数据。State feed 表示尚未确认手柄连接。
- 在 Dashboard 下方的 Speaker 区域[选择喇叭](../tools/README.md)，建议先调低音量再按 Speak。机身喇叭显示当前音量（0–10 档）。外置喇叭显示请求值（0–200%，超过 100% 使用软件增益）。拖动即生效，Mute 发送 0。网页切换不会自动启动外置服务，重启后按启动参数选择。中文朗读需要另装中文模型。
- 页面仅允许切换喇叭、朗读、点播和调音量，主程序网页仅支持切换和调音量。发送成功不能确认实际播放。音响服务与脚本的 DDS 域需相同，默认 0，可用 `--domain` 修改。局域网监听时，音响操作需输入启动终端显示的测试码。仅在可信网络使用，网页不加密，测试码不能保护 DDS 网络本身。

### 单独测试相机与 YOLO

```bash
bash third_party/install.sh --yolo
python3 scripts/vision_web.py --check
python3 scripts/vision_web.py eth0
```

第一条只需安装一次。第二条用空白图检查推理，不连接机器人。第三条启动 [前置相机页面](http://127.0.0.1:8080/)，显示行人框、置信度、检测人数、帧率和 YOLO 耗时。帧率按处理后的画面计算，耗时包含预处理、推理和检测框筛选。近距离判定依据画面占比，不能代替测距。此脚本只调用 Go2 视频服务，不读取手柄、测距或运动状态，也不发送运动指令。与完整看板切换时，先用 Ctrl+C 关闭前一个程序。

### 完整看板

`python3 scripts/web.py eth0` 单独开启只读看板，浏览器访问 [仪表盘](http://127.0.0.1:8080/) 或 [交互指南](http://127.0.0.1:8080/guide)。`--port 8090` 可更换端口。默认只在本机提供服务。跨电脑推荐 SSH 端口转发。也可以在可信的隔离局域网用 `--host` 指定本机局域网 IP，浏览器访问该 IP 和端口。监控画面没有登录和加密，能连接的人均能看到画面，不要暴露到公网。程序不保存相机录像。

- `rt/wirelesscontroller` 提供按键和四轴，`rt/sportmodestate` 提供模式编号、错误码、高度、平移和转向速度。网页「程序指令」表示当前程序最近请求的动作，Move 后三个值依次为 vx、vy、wz。只读模式无法获知其他程序的运动请求。
- 画面和检测框来自同一帧。只保留最新结果，帧率受硬件影响。无桌面环境请用网页替代 OpenCV 窗口。若视频服务不可用，检查网络、相机服务和其他占用相机的程序。

## 环境与验证

- 在 Ubuntu 22.04 x86_64 上验证了系统 Python 3.10.12 和独立的 Python 3.8.20，尚未在 Ubuntu 20.04 系统上实测。仅相机、手柄、驾驶和基本监测可运行 `bash third_party/install.sh --basic`。参阅[安装说明](../third_party/README.md)。离线演示只需 Python 标准库。若找不到 Cyclone DDS，参考 [SDK 安装说明](https://github.com/unitreerobotics/unitree_sdk2_python#faq) 配置 `CYCLONEDDS_HOME`。
- ARM64 未实测。优先在 Python 3.10 的电脑上通过网线运行。Jetson 上的 Python 3.8 需要另备适配平台的 MediaPipe Tasks 轮子，当前 PyPI 不提供对应旧版本。缺少视觉依赖时仍可运行基础脚本。x86_64 的 3.8 通过 [compat.py](../source/hellogo2/compat.py) 延迟解析 MediaPipe 类型注解，不改系统文件。
- [YOLOv8n ONNX](https://huggingface.co/inference4j/yolov8n) 和 [手势模型](https://ai.google.dev/edge/mediapipe/solutions/vision/gesture_recognizer) 由下载脚本校验，模型和音效不随仓库分发。可在联网电脑准备好 `models/` 后拷到运行目录。
- `python3 -m unittest discover -s tests` 运行离线测试。完成安装后，`python3 tests/loopback.py` 在本机 lo 的独立 DDS 域 87 模拟状态、运动服务与相机，无需机器人。回环测试不能验证真机固件、动作响应、手柄控制权切换或实际停车距离。
