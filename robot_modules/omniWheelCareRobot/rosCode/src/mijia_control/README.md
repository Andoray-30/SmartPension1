# Home Assistant 设备接入

该包通过 Home Assistant REST API 读取传感器实体并控制灯、开关等设备。主节点为
`scripts/home_assistant.py`，启动入口为 `launch/home_assistant.launch`。

## 配置

先将 `config/home_assistant.example.yaml` 复制为车端私有 `config/home_assistant.yaml`，
再填写主机地址、长期访问令牌和实体 ID。真实配置包含凭据，必须留在设备上并排除于 Git。
示例中的灯实体 ID 为本轮确认的 `light.0x54ef4410008328bf`；设备更换后要以 Home Assistant 当前实体列表为准。

## ROS 接口

| 方向 | 话题 | 含义 |
| --- | --- | --- |
| 订阅 | `/get_temperature`、`/get_humidity`、`/get_illuminance`、`/get_smoke` (`std_msgs/String`) | 请求向 HA 查询对应传感器 |
| 发布 | `/getTemperature` (`Float32`)、`/getHumidity` (`Float32`)、`/getIlluminance` (`Int32`)、`/getSmoke` (`Int32`) | 返回读数并由语音节点播报 |
| 订阅 | `/post_light` (`Int32`) | 控制灯；`0..5` 开启，`6` 及以上关闭 |
| 发布 | `/voiceWords` (`String`) | 对读取结果或设备动作进行播报 |

灯的开关测试曾确认设备有延迟，现场需给 HA 与灯泡留出响应时间。传感器读数是否有效，应以状态实体和返回话题为准，
不能将固定语音提示当成传感器实测。书房漏水提示、风扇播报与继电器动作属于不同实现路径；综合任务当前对这些动作的实际行为见导航说明。

## 排查顺序

1. `rosparam get /home_assistant/home_ip` 和各实体 ID，确认无拼写错误；不要在终端截图或日志中输出令牌。
2. `rostopic info /get_temperature` 等请求与返回话题，确认节点双方都连接。
3. 在 Home Assistant 开发者工具中检查相同实体的状态；若实体本身为 `unknown`，ROS 只能报告无有效状态。
4. 检查 ROS 日志中的请求失败类型；实现不会记录 Authorization 头或完整响应体。

以前的无效正则解析已替换为 JSON 状态读取和数值校验。示例配置不带令牌，不能单独启动真实连接。
