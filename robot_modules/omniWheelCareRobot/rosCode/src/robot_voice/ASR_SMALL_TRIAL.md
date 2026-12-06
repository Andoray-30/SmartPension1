# 本地中文流式识别与独立试验

采用 `sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23` 的三个 INT8 模型文件，核心权重合计约25MB；官方来源：

https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-transducer/zipformer-transducer-models.html#csukuangfj-sherpa-onnx-streaming-zipformer-zh-14m-2023-02-23-chinese

Python 库固定 `sherpa-onnx==1.10.46`，单独放在小车 `~/.local/share/smartpension-asr-small/libs`，不修改系统 Python、ROS Python 或现有 Anaconda 包。模型放在同目录的 `model` 子目录，不提交模型权重到 Git。

## 正式接入（2026-10-24）

`comprehensive_navigation.launch`、`voice_navigation.launch` 和 `voice_init.launch` 默认 `use_small_asr:=true`。原启动命令不变：

```bash
source ~/omniWheelCareRobot/rosCode/devel/setup.bash
roslaunch carebot_navigation comprehensive_navigation.launch start_rviz:=false
```

链路为：硬件“小易同学”唤醒 → 原 `voice_control` 唯一占用麦克风并持续发布 `/mic/pcm/deno` → `streaming_asr_node.py` → Python 3 单线程模型 → 原 `/voice_words` → 原任务处理节点。

新模式不启动旧 `call_recognition`，不构建旧离线语法，不反复开关 USB 录音，不写持续 PCM 文件。ROS 适配层使用 Python 2，模型子进程使用已有 Python 3.9，两者通过带长度和代次的管道传音频。旧 `/confidence` 参数只作用于手动回退的旧识别器。

正常模式需先唤醒；听到“我在”结束后说指令。创新模式沿用原任务的连续监听窗口。播报期间停止向模型传音频；新唤醒、播报切换、音频积压都会作废旧识别结果。记物、寻物、灯控、点名、综合任务和创新功能统一由原入口处理。

模型原文和最终指令分开记录：例如“要是放在卧室”仅在完整记物句式里纠正为“钥匙放在卧室”，不会改写任意一般谈话。未匹配现有任务词汇的内容不发布为任务命令。

启动后可用以下只读命令确认实际后端和识别结果：

```bash
rostopic echo -n 1 /voice_recognition/backend
rostopic echo /voice_recognition/raw
```

后端就绪值应为 `sherpa_onnx`，日志包含 `[asr] sherpa_onnx READY`。`raw` 同时包含 `text`、`command` 和 `accepted`。状态 `audio_missing` 表示驱动没有送来实时音频，不能据此认定麦克风硬件损坏。

已识别并接收的指令会通过 `/voice_command/ack` 请求统一声线的简短应答“收到”。普通指令在应答完成通知 `/voice_command/ack_done` 后进入原任务；停止、暂停、休眠和关闭创新功能立即执行。应答组件不可用时会超时放行，不会一直卡住任务；新唤醒使旧的待执行指令失效。这里确认的是收到了指令，具体执行成功仍由原任务反馈。

2026-10-24 现场定位到一次真实兼容错误：Python 2 的 `RosStreamHandler` 会将中文 Unicode 日志强转 ASCII，造成识别节点退出、唤醒状态丢失。已在日志与消息边界统一 UTF-8 编码，并改用车上实际 ROS 日志处理器和 String 序列化器验证中文，网络连接仍用内存替身，避免测试触发实车任务。Kinetic 两参数节流日志接口、Ctrl+C 和线程退出也已适配。

## 提前采音、模糊匹配和音量

新模型私有参数 `wake_response_delay=0.0`、`speech_resume_delay=0.0`，不再等旧识别器的一秒延时或播报后的固定间隔。旧模式的全局参数保留，便于显式回退。模型断句等待从0.7秒调到0.5秒。

统一播报节点通过 `/voice_response/active` 标记“我在”的实际播放区间。识别节点只在这段唤醒应答中保留最近1.2秒16kHz音频，在应答结束后补入新识别会话，避免用户紧接“我在”说话时丢失开头。普通任务播报不补录；新唤醒和过期音频会清空旧缓冲。仅有“我在”不触发任务，尾音与指令连读时按指令语境处理。

任务词在有限词表中允许一次增删改，并补充“综合人物”等同音词；保留关闭/停止语义优先。灯控加入“帮我开一下灯”等说法，记物加入“钥匙放卧室”等省略表达和明确的物品、房间同音词。开灯与关灯不做互相近似。

普通播报、唤醒和指令应答的默认增益统一为1.0（100%），语音 launch 也显式设置为1.0。本轮车机 Master、PCM 和默认 PulseAudio 输出均设置为100%；运行中的旧播报节点仍需手动重启以加载新的软件增益。没有新增后台音量服务。

新增15项指令/门控/预录测试，8条真实模型录音链路，以及3条“实际我在尾音+指令前0.3秒提前说出”的组合录音测试已通过。组合测试不连接 ROS master，不播放声音，不执行实车指令；现场远场与行驶噪声表现仍由手动测试确认。

需要手动回退时，先 Ctrl+C 退出整套任务，再加 `use_small_asr:=false` 重新启动同一个 launch；不要并行启动两套任务。

## 独立采音试验

以下独立采音模式用于单独评估，不能与正常语音驱动同时占用设备。正常驱动启动时会通知试验采音器退出并等待释放麦克风。

先结束现有语音任务，释放麦克风，再执行：

```bash
/home/ub/anaconda3/bin/python ~/omniWheelCareRobot/rosCode/src/robot_voice/scripts/run_asr_small_trial.py --duration 90
```

看到 JSON 中 `event: ready` 后，可以说一次“小易同学”选择声源方向，随后逐句说：启动综合任务、创新功能、开灯、关灯、钥匙放在卧室、帮我找钥匙。每句间隔约2秒。

此独立试验不播放“我在”，不发布 `/voice_words`，不执行任务、灯控或导航。结果仅显示在终端并保存到 `~/.local/share/smartpension-asr-small/field-results.jsonl`。录音是同目录的 `field-trial.pcm`；下一轮会覆盖。90秒结束或 Ctrl+C 后释放麦克风。

## 恢复安装

使用小车已有 Python 3.9 独立安装：

```bash
mkdir -p ~/.local/share/smartpension-asr-small/libs
/home/ub/anaconda3/bin/python -m pip install --target ~/.local/share/smartpension-asr-small/libs --no-deps sherpa-onnx==1.10.46
```

从官方发布下载模型压缩包，将 `tokens.txt` 及 `encoder-*.int8.onnx`、`decoder-*.int8.onnx`、`joiner-*.int8.onnx` 放到 `~/.local/share/smartpension-asr-small/model`。依赖已有 NumPy。热词在 `config/asr_small_hotwords.txt`，当前采用 `modified_beam_search`，单线程 CPU 推理。

## 2026-12-06 模型切换

- 默认模型切换为 `sherpa-onnx-streaming-zipformer-multi-zh-hans-2023-12-12` INT8，车端路径 `~/.local/share/smartpension-asr-small/model-multi-zh-hans`；旧 14M 模型保留在 `model/` 可回滚。
- `asr_small_trial.py` 自动检测模型目录下的 `bpe.vocab`：存在时使用 `modeling_unit='bpe'` 并加载 BPE 热词，否则继续使用 `cjkchar`，旧模型行为不变。
- `bpe.vocab` 由该模型的 `bpe.model` 通过 SentencePiece 导出，不提交模型权重到 Git。
- 实测：加载约 7.4 秒、RSS 约 308MB、RTF 约 0.12；完整 launch 验证 `microphone_ready`、`/mic/pcm/deno` 约 31Hz、`sherpa_onnx` 后端正常。

## 已有证据与限制

在当前 i5-7300U、8GB、Ubuntu 16.04 车机上加载成功，模型加载约2秒、进程峰值内存约146MB。官方样例及合成命令测试中，解码实时率约0.05，即1秒音频约0.05秒计算时间，不包含说话时长和结束判断等待。

初始8条合成命令中7条原文正确，其中“钥匙放在卧室”出现“要是放在卧室”的同音错误。加入限定句式纠正后，8条录音经真实模型和正式 ROS 适配层的内存测试，最终指令全部符合预期，播报期间不派发、每句没有重复派发。此测试不连接 ROS master，不打开设备，也不执行任务。

Python 2 指令与门控测试、C++ 编译和启动文件静态展开均需通过。部署后需要由使用者手动重启现有任务才能生效；尚未完成本轮真人远场和行驶噪声验收，不能把录音测试结果当成现场识别率。
