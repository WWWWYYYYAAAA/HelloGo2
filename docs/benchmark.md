# Vision benchmarks · 视觉性能对比

HelloGo2 uses Ultralytics YOLOv8n with PyTorch and MediaPipe Hands by default. Use `--backend opencv` for the previous ONNX and Gesture Recognizer pipeline. Both use the same 640 × 640 input, person threshold, box suppression and gesture controls.

| Hardware | Pipeline | YOLO mean (ms) | Full mean (ms) | Full P95 (ms) | Inference FPS |
| --- | --- | ---: | ---: | ---: | ---: |
| Desktop | OpenCV CPU | 51.73 | 64.08 | 70.79 | 15.61 |
| Desktop | Torch RTX 5090 | 4.49 | 16.01 | 22.98 | **62.45** |
| PC2 | OpenCV CPU | 125.36 | 239.85 | 264.23 | 4.17 |
| PC2 | Torch Orin NX | 37.78 | 163.38 | 243.57 | **6.12** |

Each run used the same [nine AI-generated gesture images](../examples/gestures) five times after three warm-up frames. All four runs matched all 45 labels. These are repeated examples, not a real-world accuracy estimate. Timings cover detection and gesture recognition. Camera capture, image decoding, model initialization, the web server and motion are excluded. Only YOLO uses CUDA.

## Reproduce the comparison · 复测

```bash
python3 scripts/benchmark.py --images examples/gestures --rounds 5 --device cuda
python3 scripts/benchmark.py eth0
```

Run either command from the repository root. Replace `eth0` with the Go2 interface. Omit `--device cuda` to allow CPU fallback. Camera mode captures 24 frames in memory and runs both pipelines on the same frames without issuing motion commands.

第一条命令用 9 张合成手势样本各测 5 轮。第二条从 Go2 读取 24 张画面，不保存图片。测试分别在两个独立进程里串行运行，先预热再计时。输出包含输入摘要、实际推理设备、平均耗时、95 分位耗时、手势计数和匹配数。自备图片可用 `palm-01.jpg` 等名称标记，手势名称参见[动作表](../source/hellogo2/control.py)。

在无人的 1080p 相机画面上，每台机器分别采集一组输入，每组回放两轮。本机 OpenCV 和 Torch 分别为 17.00、81.68 FPS，PC2 分别为 5.88、10.08 FPS。实时网页还包含 SDK2 相机请求、解码、传输和刷新等开销。人数、热状态和其他进程会影响结果。

默认 Torch 实时网页抽测中，无人场景本机约 16.96 FPS，PC2 约 5.44 FPS。另一段 18 秒的 PC2 测试有 80 帧，其中 61 帧检测到人，未检测到手，网页约 4.39 FPS。现场输入不同，不能把这些片段当成同图对照。

## Run either pipeline · 切换方案

```bash
python3 scripts/web_test.py eth0
python3 scripts/web_test.py eth0 --backend opencv
```

一次只运行一条命令。默认 `--device auto` 优先使用 CUDA，指定 `--device cuda` 时若 GPU 不可用则报错。可用 `--device cpu` 强制 PyTorch 在 CPU 上运行。手部识别在 CPU 上执行。测试页面不会发送运动请求。可信隔离网络可添加 `--lan`，用 PC2 的地址直接访问看板。
