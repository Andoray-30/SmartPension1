# 2026-10-24 功能整理与清理记录

本文把已实施代码、用户现场反馈和本次只读审阅区分开。它是源码索引与调试摘要，不替代厂家手册，也不把静态检查写成实车验收。

## 功能索引

| 功能 | 核心文件 | 当前依据 |
| --- | --- | --- |
| 建图与地图服务器 | `carebot_navigation/launch/gmapping_slam.launch`、地图配置 | [DOC] 启动入口存在；地图文件须按本轮 `mymap.yaml` 路径加载 |
| 单点/多点导航与归位 | `nodes/position_nav.py`、`config/position_nav_waypoints.yaml` | [FACT] 用户报告关键点多点导航与归位已跑通；多点坐标由同一配置维护 |
| 导航定位和全局/局部膨胀显示 | `launch/ld_navigation.launch`、`param/*costmap*.yaml`、`rviz/view_navigation.rviz` | [FACT] 用户反馈导航顺畅、边界显示可用；配置结构见导航 README |
| TEB | `teb_local_planner/`、`param/teb_local_planner_params.yaml` | [FACT] 原地调向零时间问题有同版本补丁并完成隔离回归；不同速度档实车反馈见验证记录 |
| 语音综合任务 | `nodes/comprehensive_care_task.py`、`launch/comprehensive_navigation.launch` | [FACT] 用户确认综合任务基础流程通过；机器人会自动 HOME 初始化并执行 Q、A、随机房间及归位 |
| 创新记物/寻物 | `nodes/innovation_memory_task.py`、`config/innovation_memory.yaml` | [FACT] 用户确认创新巡检可启动，记物与找物按语音关键词触发；数据库是车端用户数据 |
| 中文语音识别 | `xf_mic_asr_offline/`、`robot_voice/scripts/streaming_asr_node.py` | [FACT] 用户确认识别恢复并能执行开灯/记物等指令；模型运行文件在车端外置目录 |
| 统一 TTS/应答 | `robot_voice/src/voice_assistant.cpp`、`scripts_female_tts.py` | [FACT] 统一女性声线和收到指令短应答已接入；本轮增益下调至 0.7，编译后才生效 |
| Home Assistant 传感器与灯 | `mijia_control/scripts/home_assistant.py`、配置模板 | [FACT] 用户确认传感器读取及指定灯实体开关测试有效；凭据不进入仓库 |
| 串口转换板 | `iot_modules/src/IOT_net.cpp` | [INFER] 格式符已修正，需构建该包并部署后才是运行代码；本轮未启动节点验证 |

## 调试情况摘要

- **导航地图不显示**：RViz Fixed Frame、地图服务和启动所用 `map_file` 必须对应。综合任务入口默认加载地图服务器，不能只打开 RViz 或仅运行语音桥接。
- **导航短距离抖动/贴墙**：保留圆形 0.19 m 车体模型、GlobalPlanner + TEB、全局膨胀梯度和统一地图视图。普通换点不清代价地图；失败重试路径才执行恢复旋转/清图，避免每点重置规划状态。
- **TEB 原地转向失败**：系统 0.6.14 在零平移初始轨迹下得到零时间间隔；同版本局部补丁给退化初始化提供正时间种子。没有跳过碰撞检查，也未用新版参数整包替换。
- **语音一直“开机中”或中文日志后崩溃**：Python 2 ROS 日志处理器对 Unicode 的编码边界导致异常。已统一 UTF-8 日志/消息处理；小模型用单独 Python 3.9 环境和独立 PCM 管道，避免改系统 Python。
- **唤醒后首字被截断**：统一播放节点标记真实 TTS 播放区间；识别输入保留约 1.2 秒唤醒回应尾音，并处理过期音频、重复唤醒和有限模糊匹配。
- **RViz X11/OpenGL 崩溃**：出现过 Qt/X11 或 OGRE 渲染崩溃。无显示设备时用 `start_rviz:=false`；MobaXterm X11 可尝试 `LIBGL_ALWAYS_SOFTWARE=1`。不把 RViz 崩溃误判成导航节点故障。
- **智能家居灯响应延时**：灯已确认亮起后熄灭；状态查询和设备实际响应需要等待，不能即时用空状态判断失败。

## 本次清理范围与保留项

- [FACT] 新 IP 连接后未发现运行中的 ROS/导航/底盘节点；没有进程需要终止。
- [FACT] 清除了 `/home/ub/.ros/log` 下 218 个剩余 ROS 日志目录（约 762 MB），以及 ROS 源码树内 62 个 `.bak-*` 文件（约 11 MB）。此前本轮归属的五个日志目录和 ASR 现场试录 PCM/结果、旧临时采音二进制及生成样例也已清理；保留模型、部署脚本和记物数据库。
- [FACT] 源码树中没有 `.orig`、`.rej` 或 `*~` 残留；本地历史快照仍在本机但不进入上传候选。
- [FACT] 将车端综合任务节点实际版本整理后同步回车，保留路线失败恢复、初始化、传感器与房间任务；删掉未调用的人脸身份检查和旧内嵌创新巡检重复实现。创新功能由独立 `innovation_memory_task.py` 负责。综合任务默认不启动未使用的相机/人脸链路，需要调试时仍可显式开启。
- [FACT] 车端 Python 2.7 对整理后的综合任务脚本执行语法编译成功，并删除生成的 `.pyc`；三处车端文件哈希与本地文件一致。
- [FACT] 全量清单比较时，车端 `rosCode/src` 有 1747 个文件，本地有 1565 个。已从车端补入本地缺少的 `reception_task.py`、`navigation_recovery.yaml`、`watch_nav.rviz` 和两份导航检查脚本；同时同步了 ASR 对综合任务的运动互斥逻辑，以及 costmap 更新率、TEB 振荡恢复和 move_base 恢复参数。车端 `/home/ub/mymap.yaml` 与 `.pgm` 已归档到 `carebot_navigation/maps/current-robot-20261024/`，正式导航 launch 默认加载该地图。
- [FACT] 剩余 210 个车端路径差异主要为讯飞 `GrmBuilld` 的 204 个生成 `.d` 文件；另有私有 Home Assistant 配置、厂商临时文件、测试音频程序和通用 `hello_pkg` 示例，均未复制。忽略 CRLF 后仍有 25 个路径内容不同，涉及文档/测试、停用的人脸包、设备 APPID 配置及本地语音音量改动，因此源码树不是逐文件完全相同的镜像。
- [UNKNOWN] 本轮没有启动 ROS、构建 catkin 或动车，因此仅确认 Python 语法和文件同步，没有重新启动后的运行验收。C++ 语音增益调整仍在本地，需之后构建 `robot_voice` 才生效。

## 计划上传内容边界

待确认后将源码、无凭据配置模板、导航/语音/家居/转换板说明、测试工具及验证记录一起上传至 `main`。
排除 `.codex-remote-attachments/`、本地 `scratch/`、个人 Word 报告、车端真实 Home Assistant 令牌、语音模型权重、数据库、ROS 日志、录音、缓存、build/devel/install 产物。
本地工作区目前未提交；此文档不表示已经推送。
