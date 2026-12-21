# HelloGo2

用 Python 和 [Unitree SDK2](https://github.com/unitreerobotics/unitree_sdk2_python) 给 Go2 打个招呼。全程使用高层运动服务，无需 ROS。

![HelloGo2 实时看板，显示相机、YOLO 检测框、运动状态和手柄输入](docs/dashboard.png)

*预览使用 [MediaPipe 样图](https://storage.googleapis.com/mediapipe-assets/pose.jpg) 的实际 YOLO 检测结果，手柄和机器人数据为模拟值。*

## 先试一下

没有机器人也能运行 `python demo.py`，观察「发现行人 → 识别张掌 → Go2 打招呼」的过程。

连接 Go2 时，先在仓库根目录安装一次，建议使用 Python 3.10。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[vision]"
python download_models.py
```

## 每个例子只需一条命令

把 `eth0` 换成连接 Go2 的网卡名。按 Ctrl+C 退出。

| 想做什么 | 运行 |
| --- | --- |
| 实时看前置相机，按 Q 退出 | `python camera.py eth0` |
| 在终端查看手柄按下、松开和组合键 | `python controller.py eth0` |
| 检查手柄、前方距离和运动服务 | `python monitor.py eth0` |
| 打开[只读看板](http://127.0.0.1:8080)，查看 YOLO、手柄和 Go2 状态 | `python web.py eth0` |
| 用官方手柄低速驾驶 | `python drive.py eth0` |
| 原地互动，张掌打招呼、双手比心 | `python main.py eth0 --web` |

**最后两项可驱动真机。** 由老师在空旷场地操作，先阅读[实机指南](docs/guide.md)。手柄回中并松开所有键，再单独按住 L1 一秒接管。保持按住，回中后松开 L1 请求停车。网页没有控制按钮。
