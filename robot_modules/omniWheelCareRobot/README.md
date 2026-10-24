# ROS 工程总览

本目录是 SmartPension 小车 ROS Kinetic 工作空间的源码入口。日常开发位于 `rosCode/src/`；
`devel/`、`build/`、`install/` 属于工作空间生成内容，不作为源码基线上传。第三方包保留其上游许可，
本地补丁说明放在相应包目录。

## 核心功能分层

| 层 | ROS 包 | 职责 | 说明入口 |
| --- | --- | --- | --- |
| 底盘与里程计 | `base_control`、`fdilink_ahrs`、`robot_localization` | STM32 串口底盘、IMU、EKF `/odometry/filtered` | 启动配置在 `carebot_navigation/launch/`；设备端口按车配置 |
| 雷达与定位 | `lslidar_driver`、`laser_filters`、`carebot_navigation` | M10 雷达、`/scan_filtered`、地图服务、AMCL | [导航说明](rosCode/src/carebot_navigation/README.md) |
| 路径规划与任务 | `carebot_navigation`、`teb_local_planner` | GlobalPlanner + TEB、单点/多点/综合任务/语音目标 | [导航说明](rosCode/src/carebot_navigation/README.md)、[TEB 补丁](rosCode/src/teb_local_planner/README_SMARTPENSION.md) |
| 语音识别与播报 | `xf_mic_asr_offline`、`robot_voice` | 唤醒词、流式中文识别、统一指令应答、TTS | [ASR 说明](rosCode/src/xf_mic_asr_offline/README.md)、[语音说明](rosCode/src/robot_voice/README.md) |
| 创新记忆 | `carebot_navigation/innovation_memory_task.py` | 语音记物/找物、巡检期间接收指令、与综合任务互斥 | [创新功能说明](rosCode/src/carebot_navigation/INNOVATION_MEMORY.md) |
| 家居设备 | `mijia_control` | Home Assistant 传感器状态和灯光服务 | [接入说明](rosCode/src/mijia_control/README.md) |
| 串口物联网 | `iot_modules` | `/dev/IOT_net` 转换板协议读写及语音提示 | [模块说明](rosCode/src/iot_modules/README.md) |
| 视觉与相机 | `astra_launch`、`face_detect`、`face_recognition` | Astra 驱动及独立视觉示例 | 综合任务默认关闭识别；不属于导航必需链路 |

## 工作空间构建与启动

使用 ROS Kinetic/Ubuntu 16.04 环境。构建应包含仓库内 `teb_local_planner` 0.6.14 补丁包，
并按本车依赖提供 `robot_voice` 的科大讯飞 SDK 和 sherpa-onnx 小模型运行文件；模型权重、凭据及系统库不纳入仓库。

```bash
cd ~/omniWheelCareRobot/rosCode
catkin_make
source devel/setup.bash
```

单点导航、任务十二多点导航、综合任务和语音导航命令见导航说明。一次只启动一个底盘/定位/`move_base` 后端，
避免多套 launch 争用 `/cmd_vel`、AMCL 和地图。

## 配置与隐私

- `mijia_control/config/home_assistant.example.yaml` 是无令牌模板；车端私有 `home_assistant.yaml` 不提交。
- `~/.local/share/smartpension-asr-small/` 中的模型与 Python 运行库在车端本地安装，不提交。
- `~/.ros/innovation_memory.sqlite3` 是用户记忆数据，不属于代码备份。
- ROS 日志、录音、缓存、工作空间构建产物和密钥均不应加入 Git。
- 运行结果应注明 `[DOC]` 文档记载、`[FACT]` 当前设备直接确认、`[INFER]` 源码推断或 `[UNKNOWN]` 尚未确认。

### 构建提示

Windows 检出时 `.gitattributes` 为 Python、YAML、shell 和 launch 源文件固定文本换行规则；
Linux 部署后仍需确认 ROS 包依赖和脚本可执行位。Catkin 根 `CMakeLists.txt` 负责遍历 `src/` 包，
包级 `CMakeLists.txt` 负责安装节点、launch、配置及文档。
