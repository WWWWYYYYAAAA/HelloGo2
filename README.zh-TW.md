# HelloGo2

> [!WARNING]
> 目前版本並非正式版本，尚未經過全面的穩定性測試。

[English](README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [MIT 授權條款](LICENSE)

## 核心理念（候選一）

傳統的程式設計教學往往著重於學習語法、記憶 API 和理解複雜的演算法，學生很少有時間從整體的角度了解一套系統是如何設計出來的。藉助 Codex 等 AI 程式設計工具，學生可以採用由上而下的方法，從一開始就探索並建構完整的系統。學習的重點也從預先掌握實作細節，轉向釐清問題、規劃系統架構、評估不同方案，並做出有根據的工程決策。等到實際需要時，學生再深入學習背後的理論和演算法，也更容易理解它們在整個系統中扮演的角色。

- **Top-Down vs. Bottom-Up** — 由上而下與由下而上
- **Big-Picture Thinking** — 全局思維
- **Systems Thinking** — 系統思考
- **Problem Decomposition** — 問題拆解
- **Abstraction** — 抽象化
- **Trade-offs** — 取捨與權衡
- **Exploration vs. Exploitation** — 探索與利用
- **Encapsulation vs. Direct Access** — 封裝與直接存取
- **Layered vs. Flat Architecture** — 分層架構與扁平架構
- **Simplicity vs. Flexibility** — 簡潔性與彈性
- **Informed Decision-Making** — 有根據的決策
- **Learning on Demand** — 依需求學習

## 核心理念（候選二）

**即使從沒寫過程式，你也能親手把一個想法變成現實，在動手的過程中弄懂它是怎麼實現的。**

在這次工作坊裡，我們會陪你從零開始，一步步完成一個機器人小專案。每一步只介紹當下用得上的知識，遇到問題就一起找原因、試方法。當你看到自己改動的幾行程式碼讓機器人做出不同的動作，就能從這些變化中，逐漸了解機器人如何感知周遭的環境、決定下一步要做什麼。

我們希望，完成第一個專案後，你有信心提出自己的問題，也願意動手尋找答案。接下來，你想讓機器人學會什麼？

- **Computer Vision** — 電腦視覺
- **Person Detection with YOLOv8n** — 用 YOLOv8n 偵測行人
- **Bounding Boxes and Confidence Scores** — 偵測框與信心分數
- **Hand Tracking with MediaPipe Hands** — 用 MediaPipe Hands 追蹤手部
- **Hand Landmarks** — 手部關鍵點
- **Gesture Recognition** — 手勢辨識
- **State Machine** — 狀態機
- **Gesture-to-Action Mapping** — 手勢與動作的對應關係
- **Motion Control with Unitree SDK2** — 用 Unitree SDK2 控制機器人動作
- **Sensor Feedback** — 感測器回饋
- **Safety Checks** — 安全檢查
- **Testing and Debugging** — 測試與除錯

## 專案簡介

向 Go2 張開手掌，牠就會抬爪打招呼。HelloGo2 使用 Python 和 [Unitree SDK2](https://github.com/unitreerobotics/unitree_sdk2_python) 高階運動服務，整合前置相機、手勢辨識和手把，無需安裝 ROS。

![九種手勢與 Go2 動作的對應關係，圖中標示了人體偵測框和手部關鍵點](docs/dashboard.zh-CN.png)

*人物影像由 AI 生成，HelloGo2 在離線狀態下辨識手勢。左上角顯示辨識結果，右下角是對應的 Go2 動作。藍框和百分比分別是 YOLOv8n 偵測到的行人位置和信心分數，MediaPipe 則標出每隻手的 21 個關鍵點。*

## 快速開始

**沒有機器狗**，執行 `python3 scripts/demo.py`，在終端機裡觀察從發現行人到抬爪打招呼的模擬過程。

<details>
<summary>動手試試看（選做）｜改變模擬手勢</summary>

1. **找出打招呼的指令。** 在 `HelloGo2` 資料夾裡開啟終端機，輸入 `python3 scripts/demo.py`，按下 Enter。在輸出中找找 `SportClient.Hello()`，這就是讓 Go2 抬爪打招呼的指令。示範程式會模擬手勢並顯示指令，沒有機器狗和相機也能試。
2. **只改一個單字。** 猜猜看，如果把張開的手掌換成拳頭，Go2 會做什麼？開啟 [app.py](source/hellogo2/app.py)，在 `demo()` 裡找到 `"palm"`（手掌），改成 `"fist"`（拳頭）。保留半形雙引號，儲存檔案，再執行一次剛才的指令。
3. **看看猜對了沒。** 找找輸出裡有沒有 `SportClient.Sit()`，這是讓 Go2 坐下的指令。如果看到的還是 `Hello()`，檢查檔案是否已儲存，以及修改的是不是目前專案裡的那一份。把 `"fist"` 改回 `"palm"` 並儲存。再看看[上方的手勢範例](#專案簡介)，你覺得相機畫面裡有哪些線索能幫助程式分辨手掌和拳頭？

</details>

**連接 Go2**，直接使用 Ubuntu 20.04 內建的 Python 3.8 或 Ubuntu 22.04 內建的 Python 3.10。安裝腳本會設定 Cyclone DDS、SDK2 和視覺模型，無需建立虛擬環境。

```bash
git clone --recurse-submodules https://github.com/WWWWYYYYAAAA/HelloGo2.git
cd HelloGo2
bash third_party/install.sh
python3 scripts/web_test.py eth0
```

將 `eth0` 換成連接 Go2 的網路介面名稱。請在專案根目錄執行指令，一次只執行一支程式，按 Ctrl+C 結束。[安裝腳本](third_party/README.md) 支援 x86_64 和 ARM64。若使用 Jetson，請保留與 JetPack 版本相容的 PyTorch，並使用提供 Hands 介面的 MediaPipe。

**預設使用 Ultralytics YOLOv8n、PyTorch 和 MediaPipe Hands。** YOLO 會優先使用 CUDA。加上 `--backend opencv` 可切換至 ONNX 和 MediaPipe Gesture Recognizer。執行 `python3 scripts/benchmark.py eth0` 可[用同一批畫面比較兩種方案](docs/benchmark.md)。

## 專案建置大綱

![Go2 機載電腦 PC2 的開發流程。MediaPipe 追蹤手部的 21 個關鍵點。在手勢模式下，程式辨識出張開的手掌後，會呼叫 SDK2 的 Hello() 讓 Go2 抬爪。](docs/development-flow.png)

## 在網頁上練習手勢

![網頁儀表板顯示雙手比愛心的辨識結果、機器人狀態、手把輸入和音響控制](docs/web-test.zh-CN.png)

*儀表板從 AI 生成的人物影像中辨識出「雙手比愛心」。裝置讀數和影格率為模擬資料。*

開啟[即時儀表板](http://127.0.0.1:8080/)，只讓手入鏡也能辨識。偵測到多人同時做手勢時，Go2 會等待。點選 **MediaPipe** 可顯示或隱藏手部骨架。[互動指南](http://127.0.0.1:8080/guide) 提供九種手勢的示意圖。網頁預設為英文，可切換為簡體中文或繁體中文。

`web_test.py` 會顯示相機畫面、手勢、手把輸入和機器狗狀態，不會傳送運動指令。手把的原廠功能仍然有效。**音響**預設使用機身喇叭（0–10 級），可在網頁上切換至[外接喇叭](tools/README.md)（0–200%），或在啟動時加上 `--speaker external`。

Go2 機身喇叭的控制方式參考了 [unitree_webrtc_connect](https://github.com/legion1581/unitree_webrtc_connect)。

| 用途 | 指令 |
| --- | --- |
| 在本機顯示相機畫面，按 Q 結束 | `python3 scripts/camera.py eth0` |
| 在網頁上測試相機和 YOLO | `python3 scripts/vision_web.py eth0` |
| 在終端機顯示手把按鍵的按下與放開狀態 | `python3 scripts/controller.py eth0` |
| 檢查測距、手把和運動狀態 | `python3 scripts/monitor.py eth0` |
| 開啟唯讀儀表板 | `python3 scripts/web.py eth0` |
| 查詢機身喇叭，不播放聲音 | `python3 -m tools.builtin_speaker eth0` |

## 實機互動

**以下程式會控制 Go2。** 請老師先閱讀[實機指南](docs/guide.md)，確認手把可用、場地空曠、機器狗已站穩。讓搖桿回到中央，放開所有按鍵。

| 模式 | 指令 | 手把操作 |
| --- | --- | --- |
| 手勢互動 | `python3 scripts/main.py eth0` | 單獨長按 L1 一秒後放開，再次長按即可退出。 |
| 手勢拍照 | `python3 scripts/capture.py eth0` | 同樣用 L1 切換。確認 Go2 抬頭後，等 5 秒開始儲存照片。手勢不會觸發動作。 |
| 低速駕駛 | `python3 scripts/drive.py eth0` | 全程按住 L1，讓搖桿回到中央後放開 L1 停車。 |

`capture.py` 啟動時會顯示暫存目錄的路徑。每種手勢保留最近 12 張 JPEG 照片，每張照片都附有一份記錄人體偵測框和手部關鍵點的 JSON 檔案。

執行 `main.py` 後，可在網頁的 **音響 → 朗讀文字** 中輸入試聽內容，點選 **朗讀** 或按 Enter。切換模式時，音響會分別播報「Gesture mode」和「Speed mode」。

**先播放音樂，再開始跳舞。** 確認音樂開始播放後，Dance1 等待 3 秒，Dance2 等待 1 秒。前奏期間也可單按 R1 取消。預設採用快速暫存傳輸。若選擇[預先將音樂存入機身](tools/README.md)，部分韌體版本可能會提早停止播放。

**坐下與起身。** 舉起一隻握拳的手，Go2 就會坐下。連續 5 秒沒偵測到拳頭後，程式會要求 Go2 起身。倒數期間再次握拳會重新計時。站穩後仍維持手勢互動模式。

互動時有人靠近，Go2 會抬頭。連續兩秒都沒看到人或手時，頭部會自動回正，並維持互動模式。Go2 沒有執行動作時，推動搖桿會立即切回速度模式。讓搖桿回到中央，等 Go2 站穩半秒後就會恢復互動。單按 **R1** 可取消尚未執行的手勢指令，或要求停止目前的動作並停止播放錄音，手勢互動模式會繼續維持。請放開按鍵，放下手，等 Go2 站穩。軟體取消功能無法取代緊急停止。

**前跳和前撲預設為鎖定狀態。** 確認前方和落點無人後，長按 **L2** 一秒，聽到「Jump and pounce unlocked」後放開。雙手拇指朝上表示前跳，朝下表示前撲。保持手勢 0.4 秒，只讓手入鏡也可以。送出任一動作指令後，兩項動作都會自動鎖定。也可以再次長按 L2 一秒手動鎖定。

這兩項動作都要求最新的前方有效測距值 **大於 1.50 公尺**，可在儀表板調高門檻。即使關閉一般動作的測距檢查，這項限制仍然有效。起跳後按 R1 無法保證立即停止。課堂練習建議使用 `--no-forward --gesture-clearance`。

網頁伺服器預設監聽 `127.0.0.1`。在可信任的區域網路中，可使用 `--lan` 或 `--host 0.0.0.0`。網路上的其他裝置可以觀看即時影像。若要修改手勢設定，請輸入啟動程式時終端機顯示的手勢設定碼。

`main.py` 預設啟用抬頭和跳舞功能，可分別加上 `--no-look` 和 `--no-dance` 關閉。`--headless` 只關閉網頁，動作功能仍然有效。
