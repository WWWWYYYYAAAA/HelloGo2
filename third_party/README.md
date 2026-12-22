# 安装 Go2 SDK2 和 Cyclone DDS

在 Ubuntu 20.04（Python 3.8）或 Ubuntu 22.04（Python 3.10）上，使用普通用户从仓库根目录执行。使用 Git 克隆仓库，保留子模块信息。

```bash
git clone --recurse-submodules https://github.com/WWWWYYYYAAAA/HelloGo2.git
cd HelloGo2
bash third_party/install.sh
python3 scripts/web.py eth0
```

已有仓库可以直接运行安装脚本。普通 Git 克隆缺少 SDK 时，脚本会自动初始化子模块。首次安装需要联网。只在缺少 Ubuntu 软件包时调用 sudo 安装系统依赖。

| 运行命令 | 安装范围 |
| --- | --- |
| `bash third_party/install.sh` | DDS、SDK、相机、手柄、视觉、网页、机身英文语音合成，同时下载模型并自检 |
| `bash third_party/install.sh --torch` | 在已安装 SDK、OpenCV 的机器上补装默认 PyTorch 和 Hands 依赖，下载并验证权重 |
| `bash third_party/install.sh --yolo` | DDS、SDK、OpenCV 和 YOLOv8n，供 `vision_web.py --backend opencv` 测试相机，无需手势模型 |
| `bash third_party/install.sh --basic` | DDS、SDK、相机、手柄和驾驶 |
| `bash third_party/install.sh --dds-only` | 仅安装并检查 DDS |

## 文件放在哪里

- [unitree_sdk2_python](https://github.com/unitreerobotics/unitree_sdk2_python/tree/814556d15970dd2ecf1c9984e845ca02ab07e206) 是固定版本的 Git 子模块，位于 `third_party/unitree_sdk2_python/`。安装脚本把源码路径写进当前用户 Python 的 `hellogo2_sdk.pth`，不在项目根目录创建链接。此登记也会影响该用户的其他同版本 Python 程序。移动仓库后请重跑安装脚本。
- 脚本优先使用 `CYCLONEDDS_HOME` 或 `~/cyclonedds/install` 下的 0.10.x 开发库。脚本会实际加载候选库，跳过与本机架构不符的文件。没有可用版本时，脚本会下载 0.10.5 源码，按架构分别在 `third_party/cyclonedds/x86_64/` 或 `third_party/cyclonedds/aarch64/` 编译和安装。默认使用两个编译任务，内存不足时可以运行 `JOBS=1 bash third_party/install.sh`。
- Python 依赖用系统解释器的 `pip --user` 安装，不改系统 Python 的文件。脚本为 SDK 配置 `cyclonedds==0.10.2`。x86_64 可用预编译包，ARM64 在本机编译 Python 绑定。预编译的 Python 包可能优先加载自带动态库，脚本会分别打印开发库和运行时库的路径。
- `third_party/env.sh` 包含当前机器的 DDS 路径。安装过程会自动加载，不改 `~/.bashrc`。需要手工编译其他 DDS 程序时，在同一终端执行 `source third_party/env.sh`。
- 视觉模型保存在仓库根目录的 `models/`。断网部署前可在联网电脑运行 `python3 scripts/download_models.py`，然后拷贝整个模型目录。

## 验证

```bash
python3 -c "import unitree_sdk2py; print(unitree_sdk2py.__file__)"
python3 tests/loopback.py
```

第一条应指向此仓库的 `third_party/unitree_sdk2_python/`。若路径不同，请检查 `PYTHONPATH`、用户目录中的同名包及启动时是否使用了系统 Python。回环测试只使用本机 lo 和 DDS 域 87，无需 Go2。

## 视觉后端

完整安装会准备两套方案。默认的 `torch` 后端使用 [Ultralytics YOLOv8n](https://github.com/ultralytics/ultralytics) 的 PyTorch 权重和 MediaPipe Hands。脚本优先复用现有依赖。在本机新版 MediaPipe 缺少 Hands 时，旧版依赖会放入 `third_party/torch_deps/<架构>-<Python版本>/`，仅默认后端加载。原有的 `--backend opencv` 继续使用系统 Python 的 ONNX 和 Gesture Recognizer。两套方案请分别启动进程，避免两版 MediaPipe 混用。

Jetson 上请保留与 JetPack 匹配的 NVIDIA PyTorch 和 torchvision。首次部署 Python 3.8 时，如果包源缺少兼容的 Hands 安装包，请提前准备与 Python 版本和架构相符的 MediaPipe 包。PC2 使用已安装的 0.10.9，本机 Python 3.10 的 Hands 使用 0.10.21。两台机器均已用 CUDA 和相机验证。对比命令和结果见[性能测试](../docs/benchmark.md)。

`scripts/download_models.py` 校验原始 `yolov8n.pt`、ONNX 和手势模型，离线部署可复制整个 `models/`。第三方库和权重遵循各自的许可。
