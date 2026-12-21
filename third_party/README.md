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
| `bash third_party/install.sh --yolo` | DDS、SDK、OpenCV 和 YOLOv8n，供独立网页测试相机，无需手势模型 |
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

在 Ubuntu 22.04 x86_64 上测试了 3.10 和 3.8 解释器。ARM64 通过 QEMU 验证了架构识别及 ARM64 版 DDS 库和 Python 绑定的加载。尚未在原生 Ubuntu 20.04 或 ARM64 硬件上实测。ARM64 配合 Python 3.8 使用手势功能时仍需另备兼容的 MediaPipe Tasks 包。可直接用 `--yolo` 测试相机和行人检测，或用 `--dds-only` 单独配置 DDS。
