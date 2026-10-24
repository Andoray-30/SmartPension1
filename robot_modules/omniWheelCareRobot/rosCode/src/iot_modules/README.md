# 串口物联网转换板

`IOT_net` 是连接串口数据转换板的 ROS 节点，与 `mijia_control` 的 Home Assistant REST 接入是两条独立链路。
主程序 `src/IOT_net.cpp` 默认连接 `/dev/IOT_net`、9600 baud，订阅 `/IOT_cmd`，
并把转换板消息通过 `/voiceWords` 转成语音提示。具体传感器地址、帧格式与数据字段以 `include/iot_modules/IOTnet.h`
及板卡协议为准。

`scripts/IOT_net.rules` 与 `IOT_netstm.rules` 是设备枚举规则示例；`create_udev_rules.sh`、`delete_udev_rules.sh`
会提示需要人工执行的系统操作。本说明不代表本轮在车端改过 udev 或系统设备规则。

本轮源码修复把串口接收长度的格式符由 `%d` 改为 `%zu`，与 `std::string::length()` 的 `size_t` 类型匹配，
避免错误格式化日志。此处属于编译期 C++ 修改，需重新构建 `iot_modules` 后才会在车端生效。

## 排查

- 先检查转换板电源/开关及 `/dev/IOT_net` 符号链接，再确认节点打开的是该路径和 9600 baud。
- `/IOT_cmd` 无订阅者时，控制命令不会到转换板；节点“运行中”也不证明板卡有返回帧。
- 接收日志打印数据长度；主循环按协议帧长度及帧头校验后才更新数据。
- 不要把 Home Assistant 的实体 ID、REST token 与本串口板地址混用。
