# xf_mic_asr_offline 语音模块（含 2026-09-26 修复说明）

讯飞 XFMIC 六麦阵列离线命令词识别功能包。本文记录该模块在养老智能服务机器人（192.168.8.169）上
从「启动即报错」到「可正常识别」的完整排查与修复过程，供后续复现和排障参考。

- 修复日期：2026-09-26
- 修复对象：`roslaunch xf_mic_asr_offline voice_init.launch`
- 结论性质标注沿用仓库约定：`[FACT]` 现场实测、`[INFER]` 源码/配置推断、`[DOC]` 文档、`[UNKNOWN]` 待确认

---

## 1. 故障现象

启动语音模块后报：

```
write audio data failed! error code:10111
```

模块起不来，麦克风无响应。`[FACT]`

## 2. 结论速览

故障由**两个互相独立、必须同时满足**的根因造成，只修其中一个仍然起不来：

| # | 根因 | 表象错误码 | 修复位置 |
| --- | --- | --- | --- |
| A | 动态链接器加载到了**错误的 `libmsc.so`**（缺少离线识别模块 `isr_local`） | 16001 → 10107 → **10111** | `launch/voice_init.launch` |
| B | 离线资源 `.jet` 与 appid **不配对 / 已过期** | 11210 / 11212 | `config/appid_params.yaml` + `config/msc/res/asr/common.jet` |

**注意：`10111` 是下游表象，不是"未初始化"本身的问题。** 真正的首个错误在 SDK 内部日志里。`[FACT]`

---

## 3. 根因 A：加载到了错误的 `libmsc.so`

### 问题链条 `[INFER]`

1. `lib/liboffline_record_lib.so` 的 ELF 动态段里写的是 **`DT_RUNPATH`**（不是 `DT_RPATH`），内容指向
   厂商打包机器的路径 `/media/wheeltec/E65CB0105CAFD997/.../lib/x64`，**该路径在本机不存在**。
2. 动态链接器语义差异是关键：**`DT_RUNPATH` 的查找优先级低于 `LD_LIBRARY_PATH`**；而且带 `DT_RUNPATH`
   时，**可执行文件的 RPATH 不会传递给它的传递依赖**。于是这个 `.so` 的依赖 `libmsc.so` 按系统默认路径
   查找，静默命中了 `/lib/x86_64-linux-gnu/libmsc.so`（1.6 MB，root 所有，2023-05-13）。
3. 那个系统版 `libmsc.so` **没有内嵌 `isr_local.lmod` 离线识别模块**。判别方法：
   `grep -c isr_local <libmsc.so>` —— 包内 5.4 MB 版本为 **3**，系统版为 **0**。
4. 失败链条：

   ```
   LLOADER lloader.c 390 not found!
   load isr_local.lmod failed!  16001
   构建语法失败！10107
   write audio data failed! error code:10111     ← 用户看到的只是这个
   ```

### 修复 `[FACT]`

在 `launch/voice_init.launch` 的 `voice_control` 节点内显式设置 `LD_LIBRARY_PATH`，指向本包自带的 SDK 库。
因为 `LD_LIBRARY_PATH` 优先级**高于** `RUNPATH`，可以覆盖那个失效的厂商路径：

```xml
<node pkg="xf_mic_asr_offline" type="voice_control" name="xf_asr_offline_node" output="screen">
  <param name="source_path" type="string" value="$(find xf_mic_asr_offline)"/>
  <env name="LD_LIBRARY_PATH" value="$(find xf_mic_asr_offline)/lib/x64:$(optenv LD_LIBRARY_PATH)"/>
</node>
```

> 验证是否生效：`cat /proc/$(pgrep voice_control)/maps | grep libmsc`，确认路径是本包 `lib/x64/` 下那个，
> 而不是 `/lib/x86_64-linux-gnu/`。

## 4. 根因 B：`.jet` 资源与 appid 不配对 / 已过期

讯飞离线识别要求 `.jet` 资源文件的授权与运行时 appid **一致且未过期**：

- 不匹配 → `lgi appid and res appid does not match`，`errorcode = 11210`
- 已过期 → `errorcode = 11212`

### 破译方法（本次排障的关键）`[FACT]`

> **`.jet` 文件内部以明文保存着一个 32 位十六进制串，它就是 `md5(appid)`。**

SDK 日志里会把它打印出来：`[isr_local:1035:res 5 <该值>]`。两者比对即可判断是否配对。
此外 `.jet` 里还有明文的 `res_expires`，是 Unix 时间戳，**可直接读出授权到期日**。

### 各 `.jet` 实测结果 `[FACT]`

| jet (md5 前 8 位) | 绑定的 appid | 授权到期 | 可用性 |
| --- | --- | --- | --- |
| `504cbb2a` | 未知（与包内 appid 配不上） | — | ✗ |
| `ef563de2` | `md5("00035fcd")` | 2025-07-13 | ✗ 已过期 |
| `3b7497d9` | — | 2023-07-31 | ✗ 已过期 |
| **`958ecff7`** | **`md5("76d4478b")`** | **2026-12-24** | **✓ 唯一可用** |

### 修复 `[FACT]`

采用唯一可用的组合：

- `config/appid_params.yaml` → `appid: 76d4478b`
- `config/msc/res/asr/common.jet` → 使用 `958ecff7` 这一份

> **`config/call.bnf` 不要换。** 本包语法里的导航点是 `去(I|J|K|O|P|Q)点`，而仓库里 `robot_voice` 包的
> bnf 用的是 `去(B|C|D|E|F)点`。两者**不能混用**，否则识别结果与代码分支对不上。

---

## 5. 验证方法与成功判据

改完后重新 `roslaunch xf_mic_asr_offline voice_init.launch`，应看到：

- `MSPLogin() [out] 0`
- `ISR_MSG_BUILDGRAMMAR ret = 0`
- `errorcode = 0`
- `res 5 a9edc03aa153e9dd5552345f7a365c46` （= `md5("76d4478b")`，证明配上对了）
- `res_expires 1798085241` （2026-12-24，证明没过期）
- **`config/msc/res/asr/GrmBuilld/` 目录下生成了文件** —— 这是最可靠的判据，**失败时该目录恒为 0 个文件**
- 5 个节点全部存活：`xf_asr_offline_node` / `call_recognition` / `command_recognition` / `motion_control` / `refresh_mic`

### 良性日志，不用管

```
LLOADER lloader.c 390 not found!              # 可选 lmod 探测，正常
[isr_local:1197:esr_init | asr_res_path = nil]  # 正常
```

### 排障工具

- **`~/.ros/msc.cfg`** 是让 SDK 输出日志的开关。打开后日志写到 `~/.ros/msc/msc.log`、`grm_lex.log` 等，
  是排查讯飞问题的必备手段（用户态错误码往往只在这里可见）。
- 程序自身 `printf` 是块缓冲的，被 `SIGTERM` 杀掉时会丢输出 —— **以 SDK 自己的日志和 `GrmBuilld/` 文件数
  为准**，不要只看 stdout。

---

## 6. 依赖说明与第三方资源

### `lib/` 已随包纳入版本管理

本包 `lib/` 下是讯飞 MSC SDK 的**预编译动态库**，共 12 个文件、约 19 MB，覆盖四种架构：

| 目录 | 文件 | 说明 |
| --- | --- | --- |
| `lib/x64/` | `libmsc.so`(5.4 MB)、`libaiui.so`、`libhid_lib.so`、`liboffline_record_lib.so` | **本车（x86_64）实际使用** |
| `lib/x86/` | `libmsc.so` | 32 位 x86 |
| `lib/arm64/` | `libmsc.so`、`libhid_lib.so`、`liboffline_record_lib.so`、`libusb-1.0.so.0` | ARM64 |
| `lib/arm32/` | `libmsc.so`、`libhid_lib.so`、`liboffline_record_lib.so` | ARM32 |

仓库顶层 `.gitignore` 的 `*.so` 规则位于 “C/C++ and ROS build output” 一节，本意是排除**构建产物**；
这些动态库是必须随包分发的**运行依赖**，性质不同。因此本包用自带的 `.gitignore` 做了**限定范围**的例外
（只对 `lib/` 生效），仓库其他位置的 `.so` 仍照旧被忽略。

**关键校验**：`lib/x64/libmsc.so` 大小应为 **5,473,664 字节**，且 `grep -c isr_local` 返回 **3**。
含 `isr_local` 的架构为 x64 / x86 / arm64；**arm32 版本为 0** —— 该架构的 SDK 不含离线识别模块，
与本车（x86_64）无关，不影响运行。

> ⚠️ **最容易踩的坑**：系统里可能存在另一个 `/lib/x86_64-linux-gnu/libmsc.so`（1.6 MB，**无** `isr_local`）。
> 只要本包 `lib/` 的路径没被加载到（例如 `LD_LIBRARY_PATH` 未设置），就会静默命中它，重现本文的 10111 故障。
> 用 `grep -c isr_local` 可以一秒分辨两个版本。

### 其他第三方资源

- `config/msc/res/asr/common.jet`（约 9.4 MB）—— 讯飞离线识别**授权资源**，内含 `md5(appid)` 与到期时间。
- `audio/vvui_deno.pcm`（约 9.8 MB）—— 讯飞降噪模型资源。

以上连同 `lib/` 下的动态库均为讯飞专有资源，**本仓库必须保持私有**，不要公开或外传。

---

## 7. 本次修复涉及的文件

| 文件 | MD5 | 改动 |
| --- | --- | --- |
| `launch/voice_init.launch` | `12f74912f4a38d1641a5c6b42ae6d176` | 新增 `LD_LIBRARY_PATH` 环境变量（根因 A） |
| `config/appid_params.yaml` | `f02d21752d8818ac4c4b164b3ef0e89c` | appid 改为 `76d4478b`（根因 B） |
| `config/msc/res/asr/common.jet` | `958ecff7e52f0cb1f325206c790355c2` | 换成配对且未过期的授权资源（根因 B） |
| `config/call.bnf` | `4bd8e1f1ab64b6899d80500a7c130de5` | **未改动**，保持原样 |

---

## 附录：另一个独立问题 —— 语音识别对了但小车不动

排查过程中确认的、**与本语音模块无关**的另一处问题，记录备查。`[FACT]`

**现象**：语音能正确识别出"小车前进"，但小车不动。

**原因**：只启动了语音模块，**底盘驱动没启动**，`/cmd_vel` 没有订阅者，速度指令发出去无人接收。

**当前修复（2026-10-22）**：独立运行 `roslaunch xf_mic_asr_offline voice_init.launch` 时，launch 默认通过 `base_control/launch/stm32.launch` 同时启动正确的 STM32 底盘驱动（参数 `start_base` 默认 `true`）。如果父级综合任务已经启动了 `stm32_node`，需传 `start_base:=false`，避免重复打开 `/dev/stm32`。旧的 `carebot_bringup.launch` include 继续保持注释，不要启用。

**本车底盘架构**：

- 底盘驱动是 `base_control` 包的 `stm32.py`（节点名 `stm32_node`）：
  `roslaunch base_control stm32.launch`，串口 `/dev/stm32`（udev 别名 → `ttyUSB0`，CH340），波特率 **115200**。
- 旧的 `carebot_bringup.launch` 使用 `ros_arduino_bridge`（`/dev/ttyACM0`、57600）——**那套在本车上是错的**，`/dev/ttyACM0` 实际是 IMU；语音 launch 现在改为 include `base_control/launch/stm32.launch`。

**串口别名对照**（实测 `[FACT]`）：

| udev 别名 | 实际设备 | 用途 |
| --- | --- | --- |
| `/dev/art_imu` | `ttyACM0`（1a86:55d4） | IMU |
| `/dev/carebot_laser_ls` | `ttyACM1`（1a86:55d4） | 激光雷达 |
| `/dev/stm32` | `ttyUSB0`（1a86:7523 CH340） | STM32 底盘 |

**自检**：启动底盘后 `rostopic info /cmd_vel` 应看到 `Subscribers: /stm32_node`，
`rostopic hz /odom` 应有约 50 Hz 数据。

## 2026-10-24：按本轮路点语音导航

`config/call.bnf` 已扩展为支持“前往A/B/C/D/Q点”、房间名和“返回起点”等命令，
并保留原手动运动、休眠及旧 I/J/K 词句。前文“call.bnf 未改动”和 MD5 表属于此前修复记录，
不代表本轮文件。当前语法的 SHA-256 为
`8e22151db8acec6b0157f65e1d335609d5720a42311dc9cc582974614e5b6562`。

原 `command_recognition.cpp` 和手动运动修复不变。新点名由
`carebot_navigation/voice_navigation_goals.py` 订阅 `/voice_words`，查同一份正式路线配置并发送
move_base action；不在本包另存坐标，也不为新点名直接发布 `/cmd_vel`。

已有导航运行时：

```bash
source ~/omniWheelCareRobot/rosCode/devel/setup.bash
roslaunch carebot_navigation voice_navigation.launch start_navigation:=false
```

从零启动时去掉 `start_navigation:=false`。不要叠加运行旧 `voice_init.launch`，避免重复打开麦克风或底盘。
设置真实初始位姿并等待收敛后，用原唤醒词唤醒，再说“前往A点”“前往卧室”或“返回起点”。
字母与房间关系、独立/附加启动方式及验收范围见 `carebot_navigation/README.md`。
SDK 编译新 BNF 已通过；未更换 SDK、appid、授权资源或唤醒词，不需要 C++ 重编译。
# Autonomous task motion interlock

`command_recognition.cpp` and `motion_control.cpp` subscribe to
`/carebot/comprehensive_active`. While the comprehensive task owns navigation,
legacy manual motion, room-arrival voice actions and sound-following turns are
ignored. The wake word is still handled by the voice response path; it no
longer injects a chassis twitch. This interlock is part of the active car source.
