# 机器人地图、视觉与功能模块

此目录是便于团队浏览和协作的精选源码树，来源是 2026-09-26 的主工程快照及小车当前只读目录。它不是独立可直接编译的完整系统；原始完整快照仍保存在 `robot_original/`。

```text
robot_modules/
├── README.md
├── omniWheelCareRobot/
│   ├── arduinoCode/                 底盘/传感器 Arduino 固件
│   └── rosCode/
│       ├── maps/                    主工程地图
│       └── src/                     保持 ROS 原始包路径，不做重排
│           ├── base_control/        底盘控制
│           ├── carebot_bringup/     启动与集成
│           ├── carebot_navigation/  导航参数、launch、地图
│           ├── carebot_auto_gmapping/ 建图
│           ├── carebot_description/ 机器人模型
│           ├── carebot_urdf/        URDF
│           ├── carebot_follower/    跟随
│           ├── carebot_tasks/       任务逻辑
│           ├── carebot_msgs/        ROS 消息/服务
│           ├── carebot_calibration/ 底盘标定
│           ├── carebot_velocity_smoother/ 速度平滑
│           ├── face_recognition/    人脸识别
│           ├── realsense-ros/       RealSense ROS 驱动
│           ├── ros_astra_camera/    Astra 相机驱动
│           ├── astra_launch/        Astra 启动配置
│           ├── lslidar*/            激光雷达驱动与消息
│           ├── ls01d_lidar/         LS01D 雷达
│           ├── lsm10_v2/, lsx10/    M10 系列雷达
│           ├── rplidar_ros/         RPLIDAR
│           ├── art_imu_01/, fdilink_ahrs/,
│           │   razor_imu_9dof/      IMU 驱动
│           ├── laser_filters/       激光数据滤波
│           ├── robot_localization/  传感器融合定位
│           ├── ros_arduino_bridge/  ROS 与 Arduino 通信
│           ├── mijia_control/, iot_modules/ 物联网控制
│           ├── android_communication/ 安卓通信
│           ├── web_video_server/    视频服务
│           ├── teleop_twist_keyboard/ 键盘遥控
│           ├── carebot_testsuite/   测试包
│           └── 其他消息、串口及驱动依赖包
├── maps/
│   └── home/                        /home/ub/maps 单独保存的地图
├── vision/
│   ├── librealsense/                SDK 源码（不含 build 和 .git）
│   └── yolov5-mask-42-master/       独立视觉训练/推理工程
│       ├── data/, models/, utils/   数据配置、网络和工具
│       ├── pretrained/              预训练权重
│       └── runs/train/               训练结果与 best/last 权重
└── platform/
    ├── autoInstallROS/               安装脚本（仅保存，未执行）
    └── udev-rules/                   相机、雷达、底盘、IMU、麦克风规则
```

## 收录范围

- `rosCode/src` 保留原来的 ROS 包目录结构；排除了 `robot_voice/` 和 `xf_mic_asr_offline/`，避免与正在进行的语音修改冲突。包内嵌套的 `.git`、构建目录和缓存不复制；完整 Git 元数据仍在原始归档中。
- `rosCode/maps/` 和 `carebot_navigation/maps/` 是主工程地图；`maps/home/` 是 `/home/ub/maps` 的独立副本。`home/mymap.yaml` 与主工程版本不同，`home/mymap.pgm` 与主工程图像相同，请按 YAML 配置选图，不要按文件名猜测。
- YOLO 收录源码、配置、预训练权重和 `runs/train` 的训练产物；排除了约 5.3 GB 的 `runs/detect` 输出、虚拟环境和 IDE 缓存。当前 ROS 主工程与启动配置中没有发现 YOLO 调用，因此它暂按独立视觉项目保存。
- `librealsense` 只收源码，不含约 1.5 GB 的生成构建目录和 Git 历史；小车仓库里另有 `realsense-ros` ROS 驱动。
- `mijia_control/config/home_assistant.yaml` 属于原始运行配置，可能含有效令牌。该目录已按项目负责人要求收录在私有仓库中；新增协作者前请确认访问范围。

## 编译和部署提示

本目录是按功能精选的源码副本，不含完整运行环境、ROS 安装、所有独立工作区或系统服务配置。日常修改请先与原始快照对照，再通过分支和 PR 合并。任何部署到共享小车的操作仍需单独确认设备、协调使用者并取得现场许可；上传到 GitHub 不会自动部署。
