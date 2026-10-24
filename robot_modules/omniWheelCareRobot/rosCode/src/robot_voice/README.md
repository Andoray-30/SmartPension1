# 统一语音播报与指令应答

`robot_voice` 提供 `/voiceWords` 到统一语音输出的桥接，也监听传感器播报、唤醒回应和命令应答。
标准发声使用女性中文语音；播报队列由单一播放线程处理，唤醒应答可打断当前语音。

## 关键接口

| 接口 | 用途 |
| --- | --- |
| `/voiceWords` (`std_msgs/String`) | ROS 节点提交待播报文本 |
| `/voice_speaking` (`std_msgs/Bool`) | 播放期间状态，任务节点据此等待播报完成 |
| `/voice_command/ack` (`std_msgs/String`) | 指令收到后的统一短应答请求 |
| `/voice_command/ack_done` (`std_msgs/String`) | 应答完成通知，避免任务播报与确认音重叠 |
| `/awake_flag` (`std_msgs/Int8`) | ASR 窗口开关/唤醒状态协作 |

`launch/voice_assistant.launch` 将常规播报和唤醒/指令回应增益设为 `0.7`（原为 `1.0`，按 30% 系数下调）。
这是播放器增益，不等于系统声卡音量；若 ROS 外部音源仍过响，需另行调整操作系统输出音量。

## 播报后端与故障定位

- 在线语音路径由 `scripts_female_tts.py` 调用 `edge-tts` 的 `zh-CN-XiaoxiaoNeural`，缓存放在用户目录；网络/TTS 失败时回退到 `espeak`。
- 旧科大讯飞 TTS 代码和 SDK 资源仍保留作兼容材料；现行播放器脚本以 launch 和 `voice_assistant.cpp` 的执行参数为准。
- launch 未正常说话时，先看 `rosnode info /voice_assistant` 与 `/voiceWords` 是否有发布者；再确认 `edge-tts`、`play`、`espeak` 可用及系统输出设备。
- 播报任务未结束时任务节点等待 `/voice_speaking`；状态话题无连接时会使用有限等待回退，避免卡死。

ASR 模型和唤醒采音链路见 [`xf_mic_asr_offline/README.md`](../xf_mic_asr_offline/README.md) 与 [`ASR_SMALL_TRIAL.md`](ASR_SMALL_TRIAL.md)。
音量调整改变了 C++ 节点编译源码，部署前需要重新编译 `robot_voice`，然后重启现有语音任务使参数生效。
