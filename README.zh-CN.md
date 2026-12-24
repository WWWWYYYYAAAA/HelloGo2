# HelloGo2

> [!WARNING]
> 当前版本并非正式版本，尚未经过全面的稳定性测试。

[English](README.md) · **简体中文** · [繁體中文](README.zh-TW.md) · [MIT 许可证](LICENSE)

## 核心理念（候选一）

传统的编程教学往往把重点放在学习语法、记忆 API 和理解复杂算法上，学生很少有时间从全局了解一个系统是如何设计出来的。借助 Codex 等 AI 编程工具，学生可以采用自顶向下的方法，从一开始就探索和搭建完整的系统。学习的重点也从预先掌握实现细节，转向明确问题、设计系统结构、比较不同方案，并做出有依据的工程决策。等到实际需要时，学生再深入学习背后的理论和算法，也就更容易理解它们在整个系统中发挥的作用。

- **Top-Down vs. Bottom-Up** — 自顶向下与自底向上
- **Big-Picture Thinking** — 全局思维
- **Systems Thinking** — 系统性思维
- **Problem Decomposition** — 问题分解
- **Abstraction** — 抽象
- **Trade-offs** — 取舍与权衡
- **Exploration vs. Exploitation** — 探索与利用
- **Encapsulation vs. Direct Access** — 封装与直接访问
- **Layered vs. Flat Architecture** — 分层架构与扁平架构
- **Simplicity vs. Flexibility** — 简洁性与灵活性
- **Informed Decision-Making** — 有依据的决策
- **Learning on Demand** — 按需学习

## 核心理念（候选二）

**即使从没写过代码，你也能亲手把一个想法变成现实，在动手的过程中弄懂它是怎么实现的。**

在这次工作坊里，我们会陪你从零开始，一步步完成一个机器人小项目。每一步只讲眼下用得上的知识，遇到问题就一起找原因、试办法。当你看到自己改动的几行代码让机器人做出了不同的动作，就能顺着这些变化，逐渐理解机器人如何感知周围的环境、决定下一步做什么。

我们希望，完成第一个项目后，你有信心提出自己的问题，也愿意动手寻找答案。接下来，你想让机器人学会什么？

- **Computer Vision** — 计算机视觉
- **Person Detection with YOLOv8n** — 用 YOLOv8n 检测行人
- **Bounding Boxes and Confidence Scores** — 检测框与置信度
- **Hand Tracking with MediaPipe Hands** — 用 MediaPipe Hands 跟踪手部
- **Hand Landmarks** — 手部关键点
- **Gesture Recognition** — 手势识别
- **State Machine** — 状态机
- **Gesture-to-Action Mapping** — 手势与动作的对应关系
- **Motion Control with Unitree SDK2** — 用 Unitree SDK2 控制机器人动作
- **Sensor Feedback** — 传感器反馈
- **Safety Checks** — 安全检查
- **Testing and Debugging** — 测试与调试

## 项目简介

向 Go2 张开手掌，它会抬爪打招呼。HelloGo2 用 Python 和 [Unitree SDK2](https://github.com/unitreerobotics/unitree_sdk2_python) 高层运动服务连接前置相机、手势识别和手柄，无需 ROS。

![九种手势与 Go2 动作的对应关系，图中叠加了人体框和手部关键点](docs/dashboard.zh-CN.png)

*人物图像由 AI 生成，HelloGo2 离线识别手势。左上角显示识别结果，右下角是对应的 Go2 动作。蓝框和百分比来自 YOLOv8n 的行人检测，MediaPipe 标出每只手的 21 个关键点。*

## 快速开始

**没有机器狗**，运行 `python3 scripts/demo.py`，在终端观察从发现行人到抬爪打招呼的模拟过程。

<details>
<summary>动手试一试（可选）｜改变模拟手势</summary>

1. **找到打招呼的指令。** 在 `HelloGo2` 文件夹里打开终端，输入 `python3 scripts/demo.py`，按回车。在输出中找找 `SportClient.Hello()`，这就是让 Go2 抬爪打招呼的指令。演示程序会模拟手势并打印指令，没有机器狗和相机也能试。
2. **只改一个词。** 猜一猜，如果把张开的手掌换成拳头，Go2 会做什么？打开 [app.py](source/hellogo2/app.py)，在 `demo()` 里找到 `"palm"`（手掌），改成 `"fist"`（拳头）。保留英文双引号，保存文件，再运行一次刚才的命令。
3. **看看猜对了没。** 找找输出里有没有 `SportClient.Sit()`，它表示让 Go2 坐下。如果看到的还是 `Hello()`，检查一下文件有没有保存，改的是不是当前项目里的那份。把 `"fist"` 改回 `"palm"` 并保存。再看看[上方的手势示例](#项目简介)，你觉得相机画面里有哪些线索能帮程序区分手掌和拳头？

</details>

**连接 Go2**，直接使用 Ubuntu 20.04 自带的 Python 3.8 或 Ubuntu 22.04 自带的 Python 3.10。安装脚本会配置 Cyclone DDS、SDK2 和视觉模型，无需虚拟环境。

```bash
git clone --recurse-submodules https://github.com/WWWWYYYYAAAA/HelloGo2.git
cd HelloGo2
bash third_party/install.sh
python3 scripts/web_test.py eth0
```

把 `eth0` 换成连接 Go2 的网卡名。在仓库根目录运行，一次只开一个脚本，按 Ctrl+C 退出。[安装脚本](third_party/README.md) 支持 x86_64 和 ARM64。Jetson 请保留适配 JetPack 的 PyTorch，并使用带 Hands 接口的 MediaPipe。

**默认使用 Ultralytics YOLOv8n、PyTorch 和 MediaPipe Hands。** YOLO 优先使用 CUDA。加 `--backend opencv` 可切换到 ONNX 和 MediaPipe Gesture Recognizer。运行 `python3 scripts/benchmark.py eth0` 可[用同一批画面对比两套方案](docs/benchmark.md)。

## 项目构建大纲

![Go2 机载 PC2 开发流程。MediaPipe 跟踪手部的 21 个关键点。手势模式下，识别到张开的手掌后，程序调用 SDK2 的 Hello() 让 Go2 抬爪。](docs/development-flow.png)

## 在网页练习手势

![网页看板显示双手比心的识别结果、机器人状态、手柄输入和音响控制](docs/web-test.zh-CN.png)

*看板从 AI 生成的人物图像中识别出“双手比心”。设备读数和帧率为模拟数据。*

打开[实时看板](http://127.0.0.1:8080/)，只让手入镜也能识别。检测到多人同时做手势时，Go2 会等待。点击 **MediaPipe** 可显示或隐藏手部骨架。[交互指南](http://127.0.0.1:8080/guide) 里有九种手势的示意图。网页默认英文，可切换简体中文和繁體中文。

`web_test.py` 显示相机、手势、手柄和机器狗状态，不发送运动指令。手柄原厂功能仍然有效。**音响**默认使用机身喇叭（0–10 档），可在网页切换到[外置喇叭](tools/README.md)（0–200%），或启动时加 `--speaker external`。

Go2 机身扬声器的调用方式参考了 [unitree_webrtc_connect](https://github.com/legion1581/unitree_webrtc_connect)。

| 用途 | 命令 |
| --- | --- |
| 本地显示相机画面，按 Q 退出 | `python3 scripts/camera.py eth0` |
| 网页测试相机和 YOLO | `python3 scripts/vision_web.py eth0` |
| 终端显示手柄按下和松开 | `python3 scripts/controller.py eth0` |
| 检查测距、手柄和运动状态 | `python3 scripts/monitor.py eth0` |
| 打开只读看板 | `python3 scripts/web.py eth0` |
| 查询机身喇叭，不播放声音 | `python3 -m tools.builtin_speaker eth0` |

## 真机互动

**以下脚本会控制 Go2。** 请由老师先阅读[实机指南](docs/guide.md)，确认手柄可用、场地空旷、机器狗站稳。摇杆回中，松开所有按键。

| 模式 | 命令 | 手柄操作 |
| --- | --- | --- |
| 手势互动 | `python3 scripts/main.py eth0` | 单独长按 L1 一秒后松开，再次长按退出。 |
| 手势拍照 | `python3 scripts/capture.py eth0` | 同样用 L1 切换。确认抬头 5 秒后开始保存照片，手势不触发动作。 |
| 低速驾驶 | `python3 scripts/drive.py eth0` | 全程按住 L1，摇杆回中后松开 L1 停车。 |

`capture.py` 启动时会打印临时目录。每种手势保留最近 12 张 JPEG，每张照片都配有一份记录人体框和手部关键点的 JSON 文件。

运行 `main.py` 后，可在网页的 **音响 → 朗读文字** 中输入试音内容，点击 **朗读** 或按回车。切换时语音分别播报“Gesture mode”和“Speed mode”。

**舞曲先于动作播放。** 音乐播放确认后，Dance1 等 3 秒，Dance2 等 1 秒。前奏期间也可单按 R1 取消。默认使用快速临时传输。[可选的机身预存](tools/README.md) 在部分固件上会提前停播。

**坐下与起身**。举起单拳让 Go2 坐下。连续 5 秒没检测到拳头后，程序会请求起身。倒计时内重新握拳会重置计时。站稳后仍保持手势互动。

互动时有人靠近，Go2 会抬头。连续两秒看不到人和手后自动回正，仍保持互动。空闲时推杆立即切回速度模式，回中且站稳半秒后恢复互动。单按 **R1** 撤销待执行的手势，或请求停止当前动作并停止动作录音，保留手势互动。松开按键，放下手并等 Go2 站稳。软件取消不能替代急停。

**前跳和前扑初始锁定。** 确认前方和落点无人后，长按 **L2** 一秒，听到 “Jump and pounce unlocked” 后松开。双拇指朝上前跳，朝下前扑，手势保持 0.4 秒，只拍到手也可以。任一动作发出后，两项自动锁定。也可以再长按 L2 一秒手动锁定。

两项动作始终要求前方有效测距 **大于 1.50 米**，可在看板调高阈值。普通动作测距关闭时这项要求仍然有效。起跳后 R1 无法保证立即停住。课堂建议使用 `--no-forward --gesture-clearance`。

网页默认监听 `127.0.0.1`。可信局域网可用 `--lan` 或 `--host 0.0.0.0`。其他设备能看到视频，修改手势设置需输入启动终端的手势设置码。

`main.py` 默认开启抬头和舞蹈，可分别加 `--no-look` 和 `--no-dance` 关闭。`--headless` 只关闭网页，不禁用动作。
