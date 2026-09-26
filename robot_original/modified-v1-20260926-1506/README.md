# 修改后第一版代码（V1）

这是后续回滚前保留的当前实车代码与状态快照。固定标签：`modified-v1-20260926`；分支：`backup/modified-v1-20260926`。

采集时间：北京时间 2026-09-26 15:08—15:20。通过 `ssh smartpension` 连接用户提供的校园网地址，主机密钥与原小车一致。地址仅代表采集时状态，不是永久地址。

## 功能进度与证据

- [DOC] 用户现场确认：今天早晨已完成单点导航。本轮没有重新启动车辆验证该结论。
- [FACT] 当前 `ld_navigation.launch` 已修复重复雷达 TF，并选择 `mymap.yaml`。
- [FACT] 当前 `position_nav.py` 包含最后一组 seq 0–9 对应的十个 map 航点，解释器固定为 `/usr/bin/python2.7`。
- [FACT] 建图 launch、雷达 TF 配置、地图 PGM/YAML、导航 launch、十点脚本这六个关键文件的哈希与上次部署记录一致。
- [FACT] 本次采集前后未发现 rosmaster、move_base、RViz 或 position_nav 运行；设备为 Ubuntu 16.04.7 / ROS Kinetic。
- [UNKNOWN] 十点路线尚未确认完整执行成功。不得因脚本已经部署而将它标记为导航验收通过。

## 本次保存范围

共 11 个完整归档，合计 863,265,250 字节（约 863 MB）。主工程包含各自的 Git 元数据、未提交和未跟踪文件、源码、构建产物、配置和地图。

| 归档 | 实车来源 |
| --- | --- |
| main-project.tar.gz | /home/ub/omniWheelCareRobot |
| voice-system.tar.gz | /home/ub/ros_voice_system |
| catkin-workspace.tar.gz | /home/ub/catkin_ws |
| lidarM10-workspace.tar.gz | /home/ub/lidarM10_ws |
| carebot-imu-workspace.tar.gz | /home/ub/carebot_imu |
| home-maps.tar.gz | /home/ub/maps |
| music-maps.tar.gz | /home/ub/Music/maps |
| sensors.tar.gz | /home/ub/sensors |
| rviz-user-config.tar.gz | /home/ub/.rviz |
| bashrc.tar.gz | /home/ub/.bashrc |
| profile.tar.gz | /home/ub/.profile |

这不是系统镜像，也不是整个 /home/ub 的复制。没有重新归档 Anaconda、独立 yolov5 目录、librealsense、其他用户数据、系统文件和板载已烧录固件。此前整理的视觉资料仍在 robot_modules/vision；本轮未比较该目录与车上版本是否相同。

## 校验与差异

`manifest.json` 保存每个归档的 SHA-256、大小、条目数和完整 tar 流哈希。每个本地归档的解压 tar 数据流均与当前实车重新生成的完整 tar 数据流一致，包含文件内容和 tar 中的元数据。

语音工程与旧归档的完整 tar 流哈希完全一致，因此复用已验证的本地完整归档以减少校园网传输；它仍是独立、可解压的完整文件，不依赖增量恢复。

`state-before.json`、`state-after.json` 保存设备、ROS 版本、进程、磁盘、串口、udev 文件哈希和工程 Git HEAD。udev 此处只记录哈希，不代表备份了 /etc 的全部文件。

`file-differences.json` 逐条列出与两个历史快照的内容、链接和权限差异：

- 与 `1cbbb46` 建图完成后快照比较：主工程仅 ld_navigation.launch、position_nav.py 两项内容变化，无增删或权限变化；语音工程完全一致。
- 与 `9611723` 最早快照比较：主工程新增 36 项、内容变化 14 项（其中 1 项为 .git/index）、目录权限变化 2 项，无删除；语音工程完全一致。

本次采集没有修改小车源码、停止进程、启动节点或移动小车。配置及归档可能含凭据，限用户私有仓库保存；上传前已核实仓库为私有。

## 后续回滚

当前 V1 用于保留修改成果；后续回滚到最初修改前，应使用 `9611723` 的最早实车快照，而不是 `1cbbb46`。详细边界见同目录 `回滚说明.md`。本次没有执行回滚。
