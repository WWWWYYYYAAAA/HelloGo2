# HelloGo2

用 Python 和 [Unitree SDK2](https://github.com/unitreerobotics/unitree_sdk2_python) 给 Go2 打个招呼。全程使用高层运动服务，无需 ROS。

![HelloGo2 实时看板，显示相机、YOLO 检测框、运动状态和手柄输入](docs/dashboard.png)

*Go2 实机截图。网页显示前置相机画面、YOLO 行人检测框、机器人状态、手柄读数和音响测试面板。*

## 先试一下

没有机器人也能运行 `python3 scripts/demo.py`，观察「发现行人 → 识别张掌 → Go2 打招呼」的过程。

在 Ubuntu 20.04 或 22.04 上使用系统 Python 3.8 或 3.10。在仓库根目录运行一次[安装脚本](third_party/README.md)，无需虚拟环境。

```bash
bash third_party/install.sh
```

## 每个例子只需一条命令

从仓库根目录运行。把 `eth0` 换成连接 Go2 的网卡名。带网页的脚本默认启动 Dashboard，加 `--headless` 可关闭网页。一次运行一个脚本，按 Ctrl+C 退出。

| 想做什么 | 运行 |
| --- | --- |
| **综合设备测试**，相机、YOLO、手势、手柄、状态和 DDS 音响 | `python3 scripts/web_test.py eth0` |
| 实时看前置相机，按 Q 退出 | `python3 scripts/camera.py eth0` |
| 网页单独测试前置相机和 YOLO 行人检测 | `python3 scripts/vision_web.py eth0` |
| 在终端查看手柄按下、松开和组合键 | `python3 scripts/controller.py eth0` |
| 通过[音响服务](tools/README.md)说英文 | `python3 -m tools.speaker say eth0 "Hello, everyone!"` |
| 用 DDS 调节音量，0 为静音 | `python3 -m tools.speaker volume eth0 20` |
| 检查手柄、前方距离和运动服务 | `python3 scripts/monitor.py eth0` |
| 打开[只读看板](http://127.0.0.1:8080)，查看 YOLO、手柄和 Go2 状态 | `python3 scripts/web.py eth0` |
| 用手柄低速驾驶 | `python3 scripts/drive.py eth0` |
| 原地互动，含抬头、打招呼、比心和舞蹈 | `python3 scripts/main.py eth0` |

网页启动后打开 [127.0.0.1:8080](http://127.0.0.1:8080/)。首次打开默认英文。右上角可切换 **English、简体中文、繁體中文**，浏览器会记住选择。[交互指南](http://127.0.0.1:8080/guide)介绍手柄接管、停车和手势。

只测相机与 YOLO 时可用 `bash third_party/install.sh --yolo` 安装。只需要 DDS 时用 `bash third_party/install.sh --dds-only`，支持 x86_64 和 ARM64。

**综合设备测试**不会接管手柄或发送运动指令。在 Dashboard 下方的 [Speaker](http://127.0.0.1:8080/#speaker) 区域，可通过已安装的 [DDS 音响服务](tools/README.md) 朗读文字、点播录音、调音量和静音。音量滑块范围为 0–200%，拖动即生效。

**main.py 默认允许抬头和舞蹈**。有人靠近时抬头，画面中连续 2 秒无人后自动回正，保持互动模式。可分别加 `--no-look` 和 `--no-dance` 关闭。`--headless` 只关闭网页，不禁用动作。

**最后两项可驱动真机。** 由老师在空旷场地操作，先阅读[实机指南](docs/guide.md)。手柄回中并松开所有键。互动模式下单独长按 L1 一秒进入，松手后保持，再单独长按 L1 一秒请求停车并退出。短按不会退出。**空闲时推杆立即切换到原厂手动**，回中且站稳半秒后自动恢复互动。动作期间推杆不会切换。本机或 PC2 的音响服务会播报模式变化，并自动播放对应动作录音。网页可直接调音量。驾驶模式仍需全程按住 L1，回中后松手停车。网页不提供运动控制。
