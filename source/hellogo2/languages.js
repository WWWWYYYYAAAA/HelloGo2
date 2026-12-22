// 本地语言表。每行依次为简体中文、繁體中文、English。
const locales = ['zh-CN', 'zh-TW', 'en'];
const labels = {
 interactionOn: ['手势互动中 · R1 取消 · 长按 L1 退出','手勢互動中 · R1 取消 · 長按 L1 退出','Gesture mode · R1 to cancel · Hold L1 to exit'],
 voiceTitle: ['音响','音響','Speaker'],
 speakerOutput: ['声音输出','聲音輸出','Speaker output'],
 builtinSpeaker: ['机身喇叭','機身喇叭','Go2 speaker'],
 externalSpeaker: ['外置喇叭','外接喇叭','External speaker'],
 builtinVolumeHint: ['机身音量为 0–10 档，拖动立即生效。','機身音量為 0–10 級，拖曳立即生效。','Go2 volume ranges from 0 to 10. Drag to adjust immediately.'],
 builtinVolumeSent: ['机身音量已设置。','機身音量已設定。','Go2 volume updated.'],
 audioQueued: ['音频已排队。','音訊已排入佇列。','Audio queued.'],
 outputChanged: ['已切换音响，音量保持不变。','已切換喇叭，音量保持不變。','Speaker changed. Volume unchanged.'],
 voiceHint: ['进入和退出互动时，音响会播放英文提示。调节音量也会影响该音响的其他声音。','進入和退出互動時，音響會播放英文提示。調整音量也會影響此喇叭的其他聲音。','The speaker announces when gesture mode starts or ends. Volume changes also affect other audio on this speaker.'],
 volumeFooter: ['手柄切换模式 · 网页设置手势和音响','手把切換模式 · 網頁設定手勢和音響','Controller for mode changes · Gesture and speaker settings'],
 lastFrame: ['上一帧 · 正在重试','上一幀 · 正在重試','Last frame · Retrying…'],
 motionBlocked: ['运动未就绪','運動未就緒','Motion not ready'],
 idleFeed: ['手柄状态帧','手把狀態訊息','Controller state'],
 viaState: ['状态帧读数','狀態訊息讀數','State feed'],
 testControllerNotice: [
  '测试模式，手柄原厂功能仍有效',
  '測試模式，手把原廠功能仍有效',
  'Test mode · Standard controller functions are still active'
 ],
 testFooter: ['只读取机器人状态 · 可控制音响','僅讀取機器人狀態 · 可控制音響','Robot monitoring · Speaker controls'],
 program_test: [
  'web_test.py 无需按 L1。页面只显示手柄输入，原厂按键仍有效。网页只向 DDS 音响发送指令。下方的运动说明仅适用于单独启动的控制程序。',
  'web_test.py 不需要按 L1。頁面只顯示手把輸入，原廠按鍵仍有效。網頁只向 DDS 音響傳送指令。下方的運動說明僅適用於另外啟動的控制程式。',
  'You do not need to hold L1 in web_test.py. This page only sends speaker requests over DDS. The controller still operates Go2 directly. The movement instructions below apply only to separate control programs.'
 ],
 speaker: ['音响','音響','Speaker'],
 speakerHint: ['外置喇叭需要运行 DDS 音响服务。试音前请先调低音量。','外接喇叭需啟動 DDS 音響服務。試音前請先調低音量。','External speakers require the DDS speaker service. Start at a low volume.'],
 accessCode: ['输入启动网页的终端显示的测试码','輸入啟動網頁的終端機顯示的測試碼','Enter the speaker code shown in the server terminal'],
 speech: ['朗读文字','朗讀文字','Text to speech'],
 speak: ['朗读','朗讀','Speak'],
 speechHint: ['最多 120 个字符。中文需要音响主机安装中文语音模型。','最多 120 個字元。中文需要音響主機安裝中文語音模型。','Up to 120 characters. Chinese requires a Chinese voice model on the speaker host.'],
 recording: ['点播录音','播放錄音','Audio clip'],
 playClip: ['播放','播放','Play'],
 clipHint: ['音响主机需备有对应的 WAV 录音。','音響主機需備有對應的 WAV 錄音。','The selected WAV file must be on the speaker host.'],
 volume: ['目标音量','目標音量','Target volume'],
 mute: ['静音','靜音','Mute'],
 volumeHint: ['拖动即生效。超过 100% 使用软件增益，最高 200%。','拖曳即生效。超過 100% 使用軟體增益，最高 200%。','Drag to adjust immediately. Above 100%, software gain boosts audio up to 200%.'],
 speakerIdle: ['尚未发送音响指令。','尚未傳送音響指令。','No speaker commands sent yet.'],
 invalidCode: ['请检查终端显示的测试码和访问地址。','請檢查終端機顯示的測試碼和存取網址。','Check the speaker code and the address in your browser.'],
 invalidAudio: ['请检查文字、录音名称或音量。','請檢查文字、錄音名稱或音量。','Check the text, clip name or volume.'],
 speakerBusy: ['上一条指令仍在发送，请稍后再试。','上一條指令仍在傳送，請稍後再試。','Another command is being sent. Please wait.'],
 sending: ['正在通过 DDS 发送…','正在透過 DDS 傳送…','Sending over DDS…'],
 volumeSent: ['音量指令已发至 DDS，设备未返回实际音量。','音量指令已傳送至 DDS，裝置未回報實際音量。','Volume request sent over DDS. The device does not report the actual level.'],
 audioSent: ['已通过 DDS 发送，请听音响确认播放。','已透過 DDS 傳送，請聽音響確認播放。','Sent over DDS. Listen to the speaker to confirm playback.'],
 speakerUnknown: ['未收到网页服务的响应，请先确认是否已播放。','未收到網頁服務的回應，請先確認是否已播放。','No response from the web server. Check playback before retrying.'],
 speakerUnavailable: ['发送失败。请检查 DDS 音响服务、网卡和 DDS 域。','傳送失敗。請檢查 DDS 音響服務、網路介面和 DDS 域。','Could not send. Check the DDS speaker service, network interface and DDS domain.'],
 unavailable: ['未启用','未啟用','Off'],
 language: ['切换语言','切換語言','Language'],
 dashboard: ['仪表盘','儀表板','Dashboard'],
 guide: ['交互指南','互動指南','How to interact'],
 connecting: ['连接中','連線中','Connecting'],
 waiting: ['等待数据','等待資料','Waiting for data'],
 waitingDevice: ['等待设备数据','等待裝置資料','Waiting for device data'],
 checkingMode: ['正在检查当前运行模式','正在檢查目前的執行模式','Checking the current mode'],
 online: ['Go2 在线','Go2 已連線','Go2 online'],
 offline: ['Go2 未连接','Go2 未連線','Go2 offline'],
 error: ['故障','錯誤','Error'],
 lost: ['连接中断，正在重试','連線中斷，正在重試','Connection lost. Reconnecting…'],
 camera: ['前置相机','前置相機','Front camera'],
 handOverlay: ['显示手部骨架','顯示手部骨架','Show hand skeletons'],
 vision: ['相机与行人检测','相機與行人偵測','Camera and person detection'],
 cameraLive: ['相机在线','相機已連線','Camera live'],
 cameraOffline: ['暂无画面','暫無畫面','No video'],
 cameraWaiting: ['等待相机画面','等待相機畫面','Waiting for video'],
 imageAlt: ['Go2 前置相机实时画面','Go2 前置相機即時畫面','Live video from the Go2 front camera'],
 fullscreen: ['切换全屏','切換全螢幕','Toggle full screen'],
 count: ['检测人数','偵測人數','People detected'],
 proximity: ['行人判定','行人判定','Proximity'],
 gesture: ['识别手势','辨識手勢','Gesture'],
 oneAtATime: ['请一次一人','請一次一人','One at a time'],
 inference: ['推理耗时','推論耗時','Inference time'],
 near: ['有人靠近','有人靠近','Person nearby'],
 handsVisible: ['已检测到手','已偵測到手','Hands detected'],
 clear: ['无人靠近','無人靠近','No one nearby'],
 palm: ['张掌','張掌','Open palm'],
 heart: ['双手比心','雙手比心','Hand heart'],
 two_palms: ['双掌分开','雙掌分開','Two open palms'],
 fist: ['单拳','單拳','One fist'],
 two_fists: ['双拳','雙拳','Two fists'],
 thumbs_up: ['双手点赞','雙手按讚','Two thumbs up'],
 thumbs_down: ['双拇指朝下','雙拇指朝下','Two thumbs down'],
 victory: ['胜利','勝利','V sign'],
 double_index: ['双食指','雙食指','Two index fingers'],
 none: ['无','無','None'],
 robot: ['机器人状态','機器人狀態','Robot status'],
 mode: ['模式','模式','Mode'],
 distance: ['前方距离','前方距離','Distance ahead'],
 pitch: ['实际俯仰角','實際俯仰角','Measured pitch'],
 height: ['机身高度','機身高度','Body height'],
 speed: ['平移速度','平移速度','Travel speed'],
 yaw: ['转向速度','轉向速度','Turn rate'],
 command: ['程序指令','程式指令','Last command'],
 controller: ['手柄','手把','Controller'],
 connected: ['已连接','已連線','Connected'],
 disconnected: ['未连接','未連線','Disconnected'],
 left: ['左摇杆','左搖桿','Left stick'],
 right: ['右摇杆','右搖桿','Right stick'],
 keys: ['当前按键','目前按鍵','Buttons pressed'],
 unpressed: ['未按下','未按下','None'],
 readOnly: ['只读看板','唯讀儀表板','Read-only dashboard'],

 greeting: ['让 Go2 和你打招呼','讓 Go2 和你打招呼','Get Go2 to say hello'],
 prepare: ['先请老师准备场地','先請老師準備場地','Ask your teacher to prepare the space'],
 prepareText: [
  '让 Go2 在空旷处站稳。由老师操作手柄，确认可以独立停止机器人，再启动手势互动程序。',
  '讓 Go2 在空曠處站穩。由老師操作手把，確認能獨立停止機器人，再啟動手勢互動程式。',
  'Have Go2 stand still in an open area. Your teacher should hold the controller and check that they can stop Go2 independently before starting gesture mode.'
 ],
 hold: ['长按 L1 一秒进入互动','長按 L1 一秒進入互動','Hold L1 for one second to enter gesture mode'],
 holdText: [
  '运行 main.py 时，先松开所有按键，让摇杆回中。单独长按 L1 一秒，看到“手势互动中”后松手。音响会提示“Gesture mode”。松手后互动和已加载的轨迹会继续。',
  '執行 main.py 時，先放開所有按鍵，讓搖桿回到中央。單獨長按 L1 一秒，看到「手勢互動中」後放手。音響會提示「Gesture mode」。放手後互動與已載入的路徑會繼續。',
  'In main.py, release all buttons and center the sticks. Hold only L1 for one second. Release it when the dashboard shows “Gesture mode”. The speaker announces the change. Interaction and any loaded route continue after release.'
 ],
 face: ['面向相机，张开一只手','面向相機，張開一隻手','Face the camera and open one hand'],
 faceText: [
  '请轮流做手势。张开手掌保持 0.4 秒。只让手入镜也可以。',
  '請輪流做手勢。張開手掌保持 0.4 秒。只讓手入鏡也可以。',
  'Take turns. Hold an open palm for 0.4 seconds. Only your hand needs to be visible.'
 ],
 response: ['看回应，再放下手','看回應，再放下手','Wait for Go2 to respond'],
 manualText: [
  '空闲时推杆会立即切换到速度模式。松开按键，摇杆回中且站稳半秒后自动恢复互动。动作期间推杆不会切换模式，动作结束后请先回中。',
  '待命時推動搖桿會立即切換到速度模式。放開按鍵，搖桿回中且站穩半秒後自動恢復互動。動作期間推桿不會切換模式，動作結束後請先回中。',
  'Between actions, moving a stick immediately switches to speed mode. Release all buttons and center the sticks. Gestures resume after Go2 stands still for half a second. Stick input during an action is ignored until you center the sticks.'
 ],
 responseText: [
  '等 Go2 完成动作，放下手让识别结果回到“无”，再做下一次手势。',
  '等 Go2 完成動作，放下手讓辨識結果回到「無」，再做下一個手勢。',
  'Let Go2 finish the action. Then lower your hand and wait until the gesture reads “None” before trying another one.'
 ],
 gestureSettings: ['手势动作设置','手勢動作設定','Gesture settings'],
 jumpSwitch: ['允许前跳和前扑','允許前跳和前撲','Allow jump and pounce'],
 rangeSwitch: ['普通动作测距','一般動作測距','Check distance for other actions'],
 normalRange: ['普通动作 (m)','一般動作 (m)','Other actions (m)'],
 jumpRange: ['前跳和前扑 (m)','前跳和前撲 (m)','Jump and pounce (m)'],
 gestureCode: ['终端手势设置码','終端機手勢設定碼','Gesture code from terminal'],
 applySettings: ['应用设置','套用設定','Apply settings'],
 settingsHint: ['仅本次运行生效。应用后先放下手再做手势。设置不会中断当前动作，也不会更改驾驶和轨迹测距。','僅本次執行有效。套用後先放下手再做手勢。設定不會中斷目前的動作或變更駕駛與路徑測距。','Applies until restart. Lower your hands before making a new gesture. Current actions and driving or route distance checks are unchanged.'],
 settingsDraft: ['有更改待应用','有變更待套用','Unsaved changes'],
 settingsSaved: ['已应用，请先放下手。','已套用，請先放下手。','Applied. Lower your hands first.'],
 settingsChanged: ['设置已在其他页面更改，请核对后再应用。','設定已在其他頁面變更，請核對後再套用。','Settings changed elsewhere. Check the latest values before applying.'],
 settingsError: ['未确认设置，请核对当前值。','未確認設定，請核對目前值。','Update unconfirmed. Check the current settings.'],
 badGestureCode: ['请核对终端显示的手势设置码。','請核對終端機顯示的手勢設定碼。','Check the gesture code in the terminal.'],
 badRange: ['前跳和前扑距离至少为 1.50 米，且不能小于普通动作距离。','前跳和前撲距離至少為 1.50 公尺，且不能小於一般動作距離。','Use at least 1.50 m for jump and pounce and no less than the distance for other actions.'],
 clearanceOff: ['普通动作测距已关闭。','一般動作測距已關閉。','Distance checks for other actions are off.'],
 clearanceText: [
  '普通动作需超过 {m} 米。近处仍可抬头和招手，请避开前腿。',
  '一般動作需超過 {m} 公尺。近處仍可抬頭和揮手，請避開前腿。',
  'Other actions require over {m} m. Go2 can still look up and wave at close range. Stay clear of the front legs.'
 ],
 finish: ['结束互动','結束互動','Ending the interaction'],
 finishText: [
  '松开后再单独长按 L1 一秒请求停车并退出。短按不会退出。音响会提示“Speed mode”。确认动作结束并交还手柄后再靠近。关闭网页不会停止机器人。',
  '放開後再單獨長按 L1 一秒要求停止並退出。短按不會退出。音響會提示「Speed mode」。確認動作結束且控制權已交回手把後再靠近。關閉網頁不會停止機器人。',
  'Release L1, then hold it alone again for one second to request a stop and exit. A tap will not exit. The speaker announces “Speed mode”. Wait for the action to finish and control to return to the controller before approaching. Closing this page will not stop the robot.'
 ],
 gestures: ['手势与动作','手勢與動作','Gestures and actions'],
 stretch: ['伸懒腰','伸懶腰','Stretch'],
 spreadHands: ['双掌张开，向两侧分开','雙掌張開，向兩側分開','Spread two open palms apart'],
 shakeHands: ['握手','握手','Shake Hands'],
 love: ['Love','Love','Love'],
 greet: ['作揖问好','作揖問好','Greet'],
 makeFists: ['胸前并排举起双拳','胸前並排舉起雙拳','Hold both fists side by side'],
 jumpForward: ['前跳','前跳','Jump Forward'],
 thumbsUp: ['双手分开，拇指朝上','雙手分開，拇指朝上','Hold two thumbs up, hands apart'],
 sitDown: ['坐下','坐下','Sit Down'],
 makeFist: ['举起单拳坐下，松拳 5 秒后起身','舉起單拳坐下，鬆拳 5 秒後起身','Raise one fist to sit. Lower it for 5 seconds to stand up.'],
 pounce: ['前扑','前撲','Pounce'],
 thumbsDown: ['双手分开，拇指朝下','雙手分開，拇指朝下','Hold two thumbs down, hands apart'],
 forwardOff: ['前跳和前扑仅预览，不执行。','前跳和前撲僅預覽，不執行。','Jump and pounce are preview only.'],
 forwardLocked: ['前跳和前扑已锁定','前跳和前撲已鎖定','Jump and pounce locked'],
 forwardUnlocked: ['前跳和前扑已解锁一次','前跳和前撲已解鎖一次','Jump and pounce unlocked for one action'],
 forwardOn: [
  '长按 L2 一秒切换锁定。听到解锁提示后松开，双拇指朝上前跳，朝下前扑，保持 0.4 秒。前方须超过 {f} 米，动作发出后自动锁定。请先清空落点。',
  '長按 L2 一秒切換鎖定。聽到解鎖提示後放開，雙拇指朝上前跳，朝下前撲，保持 0.4 秒。前方須超過 {f} 公尺，送出動作後自動鎖定。請先清空落點。',
  'Hold L2 for 1 second to unlock or lock. Release it after the prompt. Hold both thumbs up to jump or down to pounce for 0.4 seconds. Allow over {f} m ahead and clear the landing area. One action locks both again.'
 ],
 openPalm: ['单手张开，掌心向前','單手張開，掌心向前','Show one open palm'],
 hello: ['打招呼','打招呼','Say hello'],
 makeHeart: ['双手拇指和食指围成心形','雙手拇指和食指圍成心形','Make a heart with your thumbs and index fingers'],
 makeV: ['单手比 V','單手比 V','Make a V sign with one hand'],
 pointUp: ['双手食指同时向上','雙手食指同時向上','Point both index fingers up'],
 dance1: ['舞蹈一','舞蹈一','Dance 1'],
 dance2: ['舞蹈二','舞蹈二','Dance 2'],
 danceOn: ['舞蹈已开启。','舞蹈已開啟。','Dancing enabled.'],
 cancelAction: [
  '单按 R1 取消当前动作和动作录音，保留手势互动。松开按键，放下手，等 Go2 站稳。R1 无法保证已起跳的动作立即停止。',
  '單按 R1 取消目前動作和動作錄音，保留手勢互動。放開按鍵，放下手，等 Go2 站穩。R1 無法保證已起跳的動作立即停止。',
  'Tap R1 to cancel the current action and its audio. Gesture mode stays on. Release R1, lower your hands and wait for Go2 to stand still. R1 cannot guarantee an immediate stop once Go2 is airborne.'
 ],
 danceOff: ['当前程序未启用舞蹈。','目前程式未啟用舞蹈。','Dancing is off in this session.'],
 driving: ['用手柄驾驶','用手把駕駛','Drive with the controller'],
 drivingText: [
  '运行 drive.py 时，摇杆回中后单独长按 L1 一秒。驾驶期间全程按住 L1，先回中再松手停车。',
  '執行 drive.py 時，搖桿回到中央後單獨長按 L1 一秒。駕駛期間全程按住 L1，先回中再放手停車。',
  'In drive.py, center the sticks and hold only L1 for one second. Keep holding L1 while driving. Center the sticks and release L1 to stop.'
 ],
 directions: ['前进、后退、左右平移','前進、後退、左右平移','Move forward, back or sideways'],
 rightPush: ['右摇杆左右推','右搖桿左右推','Move the right stick sideways'],
 turns: ['向左、向右转','向左、向右轉','Turn left or right'],
 driveWarning: [
  '若测距或手柄数据异常，先回中、松开 L1，让老师检查仪表盘，再重新接管。',
  '若測距或手把資料異常，先讓搖桿回到中央、放開 L1，請老師檢查儀表板，再重新接管。',
  'If range or controller data looks wrong, center the sticks and release L1. Ask your teacher to check the dashboard before taking control again.'
 ],
 teachers: ['老师如何启动','老師如何啟動','For teachers'],
 observe: ['只看画面和识别结果','只看畫面和辨識結果','View video and detections'],
 interact: ['手势互动','手勢互動','Gesture mode'],
 drive: ['低速驾驶','低速駕駛','Low-speed driving'],
 visionTest: ['仅测试相机和 YOLO','僅測試相機與 YOLO','Camera and YOLO test'],
 commandsText: [
  '在仓库根目录选择一条命令运行。将 eth0 换成实际网卡名。切换程序前先停车并交还手柄，再在终端按 Ctrl+C 退出。',
  '在專案根目錄選擇一條指令執行。將 eth0 換成實際網路介面名稱。切換程式前先停車並交還手把，再於終端機按 Ctrl+C 結束。',
  'Run one command from the project root. Replace eth0 with your network interface. Before switching programs, stop Go2, return control to the controller and press Ctrl+C in the terminal.'
 ],
 program_monitor: [
  '当前为只读监测。你可以观察识别结果，Go2 不会根据手势做动作。',
  '目前為唯讀監測。你可以查看辨識結果，Go2 不會根據手勢做動作。',
  'Monitoring only. You can see detections, but Go2 will not respond to gestures.'
 ],
 program_capture: ['长按 L1 进入或退出采集。Go2 会抬头，手势只保存图片。','長按 L1 進入或退出採集。Go2 會抬頭，手勢只儲存圖片。','Hold L1 to start or stop capture. Go2 looks up. Gestures save photos only.'],
 program_main: ['由老师用手柄切换互动模式。网页可输入文字试音、切换喇叭和调节音量。','由老師用手把切換互動模式。網頁可輸入文字試音、切換喇叭和調整音量。','Your teacher switches gesture mode with L1. Use the dashboard to try text to speech, choose a speaker and adjust volume.'],
 program_drive: ['当前为低速驾驶。由手柄控制移动，手势不会触发动作。','目前為低速駕駛。由手把控制移動，手勢不會觸發動作。','Low-speed driving. Use the controller to move. Gestures will not trigger actions.'],
 program_vision: ['当前仅测试相机和 YOLO 行人检测，不读取手柄或控制机器人。','目前僅測試相機與 YOLO 行人偵測，不讀取手把或控制機器人。','Camera and YOLO test. This program only detects people. It neither reads the controller nor commands Go2.'],
 noService: ['未连接到服务，请先检查终端中的程序。','未連線到服務，請先檢查終端機中的程式。','Service unavailable. Check the program in the terminal.']
};

// 只在网页翻译服务端消息，SDK 方法名、数值和按键名保持原样。
const messages = {
 'YOLOv8n 输出含 NaN 或 Inf，无法判断是否有人':['YOLOv8n 輸出含 NaN 或 Inf，無法判斷是否有人','YOLOv8n returned NaN or Inf. Person detection unavailable.'],
 '已切换到速度模式':['已切換至速度模式','Speed mode'],
 '相机坏帧，正在重试':['相機影像損壞，正在重試','Damaged frame skipped. Retrying…'],
 '等待数据':['等待資料','Waiting for data'],
 '只读':['唯讀','Read only'],
 '只读监测':['唯讀監測','Monitoring only'],
 '原厂手柄':['原廠手把','Native controller'],
 '等待运动状态':['等待運動狀態','Waiting for motion data'],
 '等待手柄连接确认':['等待確認手把連線','Waiting for controller link'],
 '等待手柄按键确认':['等待確認手把按鍵','Waiting for direct button input'],
 '请等待 Go2 静止':['請等待 Go2 靜止','Wait for Go2 to stop moving'],
 '请检查机身高度和姿态':['請檢查機身高度和姿態','Check body height and orientation'],
 '请先用手柄让 Go2 站稳并进入行走模式':['請先用手把讓 Go2 站穩並進入行走模式','Use the controller to stand Go2 in walking mode first'],
 '等待手柄':['等待手把','Waiting for controller'],
 '摇杆数据异常':['搖桿資料異常','Invalid stick data'],
 '测距缺失或无效':['測距缺失或無效','Range data missing or invalid'],
 '前方距离不足或无效':['前方距離不足或無效','Too close ahead or invalid distance'],
 '等待实时画面':['等待即時畫面','Waiting for live video'],
 '已请求停车，请回中摇杆以交还手柄':['已要求停止，請讓搖桿回到中央以交還手把','Stop requested. Center both sticks to return control.'],
 '控制循环超时':['控制迴圈逾時','Control loop timed out'],
 '速度模式，单独长按 L1 接管':['速度模式，單獨長按 L1 接管','Speed mode. Hold only L1 to take over.'],
 '速度模式，等待动作冷却':['速度模式，等待動作冷卻','Speed mode. Waiting for the cooldown.'],
 '速度模式，回中后恢复互动':['速度模式，回中後恢復互動','Speed mode. Center the sticks to resume gestures.'],
 '摇杆已回中，等待站稳':['搖桿已回中，等待站穩','Sticks centered. Waiting for Go2 to stand still.'],
 '请回中摇杆后再操作':['請讓搖桿回中再操作','Center the sticks before using them again'],
 '请松开所有按键并回中':['請放開所有按鍵並讓搖桿回到中央','Release all buttons and center both sticks'],
 '确认 L1 长按':['確認 L1 長按','Keep holding L1'],
 '按键已变化，请重新回中':['按鍵已變更，請讓搖桿回到中央','Button input changed. Center both sticks again.'],
 '等待接管后的手柄数据':['等待接管後的手把資料','Waiting for controller data after takeover'],
 'SDK 速度模式':['SDK 速度模式','SDK speed mode'],
 '等待舞曲开始，单按 R1 取消':['等待舞曲開始，單按 R1 取消','Waiting for music. Tap R1 to cancel.'],
 '舞曲前奏，单按 R1 取消':['舞曲前奏，單按 R1 取消','Music intro. Tap R1 to cancel.'],
 '等待动作完成，单按 R1 取消':['等待動作完成，單按 R1 取消','Action in progress. Tap R1 to cancel.'],
 '停止动作未确认，请检查真机并长按 L1 退出':['停止動作未確認，請檢查機器人並長按 L1 退出','Stop unconfirmed. Check Go2 and hold L1 to exit.'],
 '已请求停止动作，等待站稳并松开按键':['已要求停止動作，等待站穩並放開按鍵','Stop requested. Release the button and wait for Go2 to stand still.'],
 '已取消自动起身，长按 L1 交还手柄':['已取消自動起身，長按 L1 交還手把','Auto stand cancelled. Hold L1 to return control to the controller.'],
 '动作取消后请放下手':['動作取消後請放下手','Lower your hands after cancelling.'],
 '等待手势恢复':['等待手勢恢復','Waiting for the gesture to return'],
 '已取消动作，等待手势':['已取消動作，等待手勢','Action cancelled. Waiting for a gesture.'],
 '前跳和前扑已锁定，长按 L2 一秒解锁':['前跳和前撲已鎖定，長按 L2 一秒解鎖','Jump and pounce locked. Hold L2 for 1 second to unlock.'],
 '前跳和前扑已解锁，松开 L2 后做手势':['前跳和前撲已解鎖，放開 L2 後做手勢','Unlocked. Release L2 before making a gesture.'],
 '长按 L2 一秒重新锁定':['長按 L2 一秒重新鎖定','Hold L2 for 1 second to lock again.'],
 '回正并确认姿态':['回正並確認姿態','Leveling and checking posture'],
 '等待动作完成':['等待動作完成','Waiting for the action to finish'],
 '继续按住 L1 退出互动':['繼續按住 L1 退出互動','Keep holding L1 to exit'],
 '请保持周围空旷，仍可抬头和招手':['請保持周圍空曠，仍可抬頭和揮手','Please keep the area clear. Looking up and waving are available.'],
 '轨迹已停，重新进入互动后可启动':['路徑已停止，重新進入互動後可啟動','Route stopped. Re-enter gesture mode to restart it.'],
 '等待进入姿态模式':['等待進入姿態模式','Waiting for pose mode'],
 '正在抬头':['正在抬頭','Looking up'],
 '已抬头，等待手势':['已抬頭，等待手勢','Head raised. Waiting for a gesture.'],
 '抬头未确认，仍可识别手势':['抬頭未確認，仍可辨識手勢','Pitch not confirmed. Gestures still available.'],
 '回正并确认测距':['回正並確認測距','Leveling and checking distance'],
 '请放下手后重试':['請放下手後重試','Lower your hand and try again'],
 '等待姿态复位':['等待姿態復位','Returning to level'],
 '原地等待行人':['原地等待行人','Standing by for a person'],
 '保持抬头，等待手势':['保持抬頭，等待手勢','Holding head up. Waiting for a gesture.'],
 '暂未看到行人，保持互动':['暫時未看到行人，保持互動','Person out of view. Gesture mode stays on.'],
 '行人靠近，等待手势':['行人靠近，等待手勢','Person nearby. Waiting for a gesture.'],
 '已检测到手，等待手势':['已偵測到手，等待手勢','Hands detected. Waiting for a gesture.'],
 '多人同时做手势，请一次一人':['多人同時做手勢，請一次一人','Multiple people gesturing. Please take turns.'],
 '已识别舞蹈手势，舞蹈未启用':['已辨識舞蹈手勢，舞蹈未啟用','Dance gesture detected. Dancing is off.'],
 '已识别前跳或前扑，仅预览':['已辨識前跳或前撲，僅預覽','Jump or pounce detected. Preview only.'],
 '前向动作未执行，前方距离不足或未知':['前向動作未執行，前方距離不足或未知','Jump or pounce blocked. Front clearance is insufficient or unknown.'],
 '等待站稳，长按 L1 退出互动':['等待站穩，長按 L1 退出互動','Waiting for Go2 to stand steady. Hold L1 to exit.'],
 '坐姿保持，松拳 5 秒后起身':['坐姿保持，鬆拳 5 秒後起身','Seated. Release your fist for 5 seconds to stand up.'],
 '松拳计时中，重新握拳可取消起身':['鬆拳計時中，重新握拳可取消起身','Standing up soon. Make a fist again to cancel.'],
 '起身前请确认前方距离':['起身前請確認前方距離','Check front clearance before standing up.'],
 '坐下未确认，长按 L1 交还手柄':['坐下未確認，長按 L1 交還手把','Sit unconfirmed. Hold L1 to return control.'],
 '起身未确认，长按 L1 交还手柄':['起身未確認，長按 L1 交還手把','Stand-up unconfirmed. Hold L1 to return control.'],
 '已站稳，等待手势':['已站穩，等待手勢','Standing steady. Waiting for a gesture.'],
 '数据正常':['資料正常','Data live'],
 '图像解码失败':['影像解碼失敗','Image decoding failed'],
 '相机图像解码失败':['相機影像解碼失敗','Camera image decoding failed'],
 '网页视频编码失败':['網頁影片編碼失敗','Video encoding failed']
};

function translateMessage(text, index) {
 // 兼容仍在发送旧版中文提示的测试服务。
 if(text==='testControllerNotice' || text===labels.testControllerNotice[0]){
  return labels.testControllerNotice[index];
 }
 if(!text || index===0) return text;
 const translated=messages[text];
 if(translated) return translated[index-1];
 const en=index===2;
 if(text.startsWith('轨迹 ')) return (en?'Route ':'軌跡 ')+text.slice(3);
 if(text.startsWith('前方距离不足，需大于 ')){
  return (en?'Front clearance must exceed ':'前方距離需大於 ')+text.slice(text.indexOf(' ')+1);
 }
 if(text.startsWith('运动状态不允许接管 ')){
  return (en?'Motion state blocks control ':'運動狀態不允許接管 ')+text.slice(text.indexOf('('));
 }
 if(text.startsWith('运动状态缺失或异常 ')){
  return (en?'Motion data missing or invalid ':'運動狀態缺失或異常 ')+text.slice(text.indexOf('('));
 }
 const retry=text.match(/^相机暂不可用 \(([^)]+)\)，正在重试$/);
 if(retry) return en?'Camera unavailable ('+retry[1]+'). Retrying…':'相機暫時無法使用 ('+retry[1]+')，正在重試';
 if(text.startsWith('视觉异常 ')){
  return (en?'Vision error · ':'視覺異常 · ')+translateMessage(text.slice(5),index);
 }
 return text;
}
