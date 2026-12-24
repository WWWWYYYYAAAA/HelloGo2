# HelloGo2

> [!WARNING]
> This is not an official release. HelloGo2 has not undergone comprehensive stability testing.

**English** · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [MIT License](LICENSE)

## Main Idea — Candidate 1

Traditionally, programming education has focused on learning syntax, memorizing APIs, and understanding complex algorithms, often leaving little time for students to develop a big-picture understanding of how systems are designed. With AI coding tools like Codex, students can now adopt a top-down approach, exploring and building complete systems from the very beginning. The emphasis shifts from mastering implementation details upfront to defining problems, structuring systems, evaluating alternatives, and making informed engineering decisions. Students can then explore the underlying theories and algorithms as the need arises, with a clearer understanding of how they contribute to the overall system.

- **Top-Down vs. Bottom-Up**
- **Big-Picture Thinking**
- **Systems Thinking**
- **Problem Decomposition**
- **Abstraction**
- **Trade-offs**
- **Exploration vs. Exploitation**
- **Encapsulation vs. Direct Access**
- **Layered vs. Flat Architecture**
- **Simplicity vs. Flexibility**
- **Informed Decision-Making**
- **Learning on Demand**

## Main Idea — Candidate 2

**Even if you’ve never written code, you can bring an idea to life and learn how it works along the way.**

In this workshop, we’ll build a small robotics project together. We’ll guide you step by step, explain each idea when you need it, and help you figure out what to try when something goes wrong. As you see how your changes affect the robot’s behavior, you’ll start to see how a robot senses its surroundings and decides what to do.

By the end, we hope you’ll have the confidence to ask a question of your own and try a change to find the answer. What would you like your robot to do next?

- **Computer Vision**
- **Person Detection with YOLOv8n**
- **Bounding Boxes and Confidence Scores**
- **Hand Tracking with MediaPipe Hands**
- **Hand Landmarks**
- **Gesture Recognition**
- **State Machine**
- **Gesture-to-Action Mapping**
- **Motion Control with Unitree SDK2**
- **Sensor Feedback**
- **Safety Checks**
- **Testing and Debugging**

## Project overview

Show Go2 an open palm and it raises a paw. HelloGo2 connects the front camera, hand gestures and the controller using Python and the [Unitree SDK2](https://github.com/unitreerobotics/unitree_sdk2_python) high-level motion service. No ROS required.

![Nine hand gestures and their Go2 actions, with person boxes and hand landmarks](docs/dashboard.png)

*HelloGo2 recognized these AI-generated gestures offline. The top-left label shows the gesture. YOLOv8n supplies the person box and detection confidence. MediaPipe tracks 21 landmarks per hand. The Go2 action appears at bottom right.*

## Try it

**Without a robot**, run `python3 scripts/demo.py` to follow a simulated greeting in the terminal.

<details>
<summary>Optional experiment: Change the simulated gesture</summary>

1. **Find the greeting.** Open a terminal in the `HelloGo2` folder and run `python3 scripts/demo.py`. Look for `SportClient.Hello()` in the output. That’s the command to raise a paw. The demo simulates the gesture and prints the command, so you can try it without a robot or camera.
2. **Change one word.** What do you think Go2 would do if you made a fist? Open [app.py](source/hellogo2/app.py), find `"palm"` inside `demo()`, and replace it with `"fist"`. Keep the quotation marks, save the file, and run the same command again.
3. **Check your prediction.** Look for `SportClient.Sit()`. If you still see `Hello()`, check that you saved the file in the same project folder. Change `"fist"` back to `"palm"` and save. Now look at the [gesture examples above](#project-overview). What clues could a camera use to tell an open hand from a fist?

</details>

**With Go2**, use system Python on Ubuntu 20.04 (3.8) or 22.04 (3.10). The installer sets up Cyclone DDS, SDK2 and the vision models without a virtual environment.

```bash
git clone --recurse-submodules https://github.com/WWWWYYYYAAAA/HelloGo2.git
cd HelloGo2
bash third_party/install.sh
python3 scripts/web_test.py eth0
```

Replace `eth0` with the network interface connected to Go2. Run one script at a time from the repository root. Press Ctrl+C to quit. The [installer](third_party/README.md) supports x86_64 and ARM64. On Jetson, keep the PyTorch build for your JetPack version and install MediaPipe with Hands support.

**Vision defaults to Ultralytics YOLOv8n with PyTorch and MediaPipe Hands.** YOLO uses CUDA when available. Add `--backend opencv` for ONNX and MediaPipe Gesture Recognizer. Run `python3 scripts/benchmark.py eth0` to [compare both on the same frames](docs/benchmark.md).

## Project Build Outline

![Development workflow on Go2’s onboard PC2. MediaPipe tracks 21 hand landmarks. In gesture mode, an open palm triggers the SDK2 Hello() command and Go2 raises a paw.](docs/development-flow.png)

## Practice on the dashboard

![Web dashboard showing a hand heart, robot status, controller input and speaker controls](docs/web-test.png)

*The dashboard recognized a hand heart in an AI-generated image. Device readings and frame rate are simulated.*

Open the [dashboard](http://127.0.0.1:8080/). You can practice with just your hands in view. Go2 waits when it detects multiple people gesturing. **MediaPipe** toggles the hand skeletons. The [interaction guide](http://127.0.0.1:8080/guide) shows all nine gestures. The dashboard opens in English and also supports Simplified and Traditional Chinese.

`web_test.py` shows the camera, gestures, controller and robot state without sending motion commands. The controller stays active. **Speaker** uses the built-in speaker by default (0–10). Select the [external speaker](tools/README.md) (0–200%) there or start with `--speaker external`.

Go2’s built-in speaker integration was inspired by [unitree_webrtc_connect](https://github.com/legion1581/unitree_webrtc_connect).

| Task | Command |
| --- | --- |
| View the camera locally, press Q to quit | `python3 scripts/camera.py eth0` |
| Test the camera and YOLO in a browser | `python3 scripts/vision_web.py eth0` |
| Print button presses and releases | `python3 scripts/controller.py eth0` |
| Check range, controller and motion status | `python3 scripts/monitor.py eth0` |
| Open the read-only dashboard | `python3 scripts/web.py eth0` |
| Query the built-in speaker silently | `python3 -m tools.builtin_speaker eth0` |

## Run on the robot

**These scripts can move Go2.** A teacher should review the [robot guide in Chinese](docs/guide.md), check the controller and keep the area clear. Start with Go2 standing still, sticks centered and buttons released.

| Mode | Command | Controller |
| --- | --- | --- |
| Gesture interaction | `python3 scripts/main.py eth0` | Hold L1 alone for one second, then release. Repeat to exit. |
| Gesture photos | `python3 scripts/capture.py eth0` | Use the same L1 toggle. Go2 looks up and saves photos after five seconds. Gestures trigger no actions. |
| Low-speed driving | `python3 scripts/drive.py eth0` | Keep L1 held. Center the sticks before releasing L1 to stop. |

`capture.py` prints its temporary folder at startup. It keeps the latest 12 JPEGs per gesture, each paired with a JSON file containing the person box and hand landmarks.

In `main.py`, type a phrase in **Speaker → Text to speech** and click **Speak** or press Enter. The speaker announces “Gesture mode” or “Speed mode” when control changes.

**Dance timing.** Music starts first. Go2 receives Dance1 after 3 seconds and Dance2 after 1 second. Tap R1 during the intro to cancel. The default speaker uses fast temporary transfers. [Optional audio preloading](tools/README.md) can cut music short on some firmware.

**Sit and stand.** Raise one fist to sit. If the camera sees no fist for five seconds, HelloGo2 asks Go2 to stand up. Make a fist again during the countdown to restart the timer. Gesture mode stays on.

In gesture mode, Go2 looks up when someone approaches and levels out after two seconds without a person or hands in view. Between actions, moving a stick immediately switches to speed mode. Center the sticks and keep Go2 still for half a second to resume. Tap **R1** to cancel any pending gesture, request a stop for the current action and stop its audio. Gesture mode stays on. Release it, lower your hands and wait for Go2 to stand still. This is not an emergency stop.

**Jump and pounce start locked.** Clear the path and landing area. Hold **L2** for one second, listen for “Jump and pounce unlocked”, then release. Hold both thumbs up to jump or down to pounce for 0.4 seconds. Only the hands need to be visible. Either action locks both again. Hold L2 again for one second to lock manually.

Both actions require a fresh front distance **over 1.50 m**, even when other distance checks are off. The dashboard can raise this threshold. R1 cannot guarantee an immediate stop once Go2 is airborne. Use `--no-forward --gesture-clearance` for classroom practice.

The web server listens on `127.0.0.1` by default. On a trusted private network, use `--lan` or `--host 0.0.0.0`. Anyone on that network can view the video. Changing gesture settings requires the gesture code printed in the terminal.

Use `--no-look` or `--no-dance` with `main.py` to disable those actions. `--headless` closes the web interface only.
