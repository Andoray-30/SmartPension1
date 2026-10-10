# 小车当前状态备份（2026-10-10）

此目录在将测试完成版部署到小车之前，从小车当前文件现场采集。小车项目中的未提交改动和未跟踪源码也纳入了此快照；不要把小车自己的 `.git` 历史误认为完整现场状态。

## 内容

- `omniWheelCareRobot/arduinoCode/`：当前 Arduino 和底盘源码。
- `omniWheelCareRobot/rosCode/src/`：当前 ROS 源码、启动文件、参数、包内地图和功能资源。
- `home-maps/`：用户目录中的地图副本。
- `manifest.txt`：来源提交、现场工作树差异、原始归档校验和以及省略项。

## 完整现场归档

Git 分支保存可审查的源码和地图。完整当前项目（含 `.git`、build/devel/install、实际 Home Assistant 凭据和生成数据）另存为本地文件：

`scratch/robot-live-20261010.tar.gz`

不要把这个完整归档或真实令牌提交到 GitHub。

## 从此分支恢复源码

此快照位于 `robot_snapshots/current-robot-20261010/`，不是 ROS 工作空间原路径。恢复时把 `omniWheelCareRobot/` 内容映射回小车 `/home/ub/omniWheelCareRobot/`，并把 `home-maps/` 中所需地图放回对应位置。ROS `src/CMakeLists.txt` 在小车上是指向系统 Catkin 文件的符号链接；在 Ubuntu ROS Kinetic 环境恢复时应按 manifest 中的目标重建该链接。

该分支用于回看部署前现场，不覆盖 `main` 的测试完成版。
