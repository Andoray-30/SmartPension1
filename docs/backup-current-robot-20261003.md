# 当前小车测试完成版备份说明

本目录对应 2026-10-03 完成测试后的 SmartPension 小车代码状态。备份源是小车当前工作树，而不是某一个 Git 提交；因此保留了当天其他协作者的源码、配置、导航点和功能实现。

## 已覆盖的功能

- 12 点 `map` 坐标多点导航
- 地图加载、AMCL、DWA 和局部代价地图参数
- 激光雷达滤波与急停
- STM32 底盘、IMU、里程计和模型显示
- Home Assistant 温湿度、光照、烟雾读取和灯光控制
- 语音识别、持续运动控制和“晓晓”语音播报
- 原有 IOT 模块、相机、视觉和其他 ROS 功能包

## 目录说明

- `robot_modules/omniWheelCareRobot/`：测试完成时的源码、启动文件、配置和语音资源。
- `robot_modules/omniWheelCareRobot/runtime/maps/`：已验证地图及地图副本。
- `robot_modules/omniWheelCareRobot/runtime/verified-artifacts/`：已验证的语音编译产物。
- `robot_modules/omniWheelCareRobot/rosCode/src/mijia_control/config/home_assistant.example.yaml`：不含令牌的配置模板。

## 凭据和生成文件

实际 `home_assistant.yaml`、访问令牌、SSH 密钥和 ROS 日志不提交到 Git。完整原始工作树和包含本地凭据的归档只保存在本机受保护的暂存区，不作为 GitHub 内容。

`build/`、`devel/`、`install/` 等编译中间文件不作为源码提交；已验证的语音可执行文件单独保留在 `runtime/verified-artifacts/`。需要重新生成时，应先恢复源码和依赖，再按 ROS 工作空间重新编译。

## 回滚原则

1. 先停止相关 ROS launch 和节点。
2. 从 `main` 的本次备份提交恢复源码、地图和配置模板。
3. 在小车上单独补齐本地令牌配置。
4. 重新编译工作空间后再启动功能。

主分支作为当前可用版本；`backup/*` 分支只作为历史恢复点保留。后续修改应从同步后的 `main` 创建短期功能分支，验证完成后合并回 `main`，不再长期保留测试分支。
