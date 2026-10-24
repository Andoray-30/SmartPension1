# 统一导航入口（2026-10-24）

本轮适配圆形车体和 ROS Kinetic，不新增独立急停、视觉避障或底盘速度控制器。
源码以本地 Git 工作区为准；未执行 GitHub 提交或推送。

## 算法和几何

`地图/AMCL → GlobalPlanner → TEB → /cmd_vel → STM32`。
单点、多点、归位和服务任务共用一个 `move_base`，不要同时启动多个导航 launch。

设置 `2D Pose Estimate` 后，初始化节点会调用 AMCL 的静止更新服务约 4 秒，
随后刷新旧代价层，并发布 `/navigation/localization_ready`。
它不发布速度、不增加独立避障或急停控制；多点任务收到本轮初始化完成消息后才出发，
并使用收敛后的实际定位作为归位点，而不是最初鼠标估计的位置。
单点导航请等待终端出现 `Localization initialization complete`，且激光与墙线贴合后再选目标。

运动定位校正门槛现为平移 `0.05 m`、转角 `0.08 rad`（原为 `0.25 m`、`0.2 rad`），
以便更及时地用激光修正里程计误差；它不是固定定位频率，也不保证消除所有定位偏移。
正式单点、多点、综合和语音导航入口均通过 `ld_navigation.launch` 加载此配置；
历史雷达入口仍保留各自参数，不作为本车的正式启动方式。
定位门槛调整时未改动雷达、代价地图频率、TEB 速度和圆形碰撞边界；
后续两轮小幅提速仅调整下述速度/加速度，其他配置继续保留。
修改 YAML 不需要重新编译；已经运行的 AMCL 需动态重配置或重启导航才能应用。
动态重配置会按最近一次发布位姿重新初始化粒子滤波器，测试前应重新设置真实初始位姿并等待收敛。

- 用户测得车体直径约 30–35 cm。采用上限半径 17.5 cm，加 1.5 cm 余量，
  全局/局部 costmap 和 TEB 均为 **19 cm 圆形有效半径**，padding 为零。
  该圆必须以实际 `base_link` 中心为圆心；若突出部件或中心偏移超出该圆，需要重新测量。
- 全局保留 45 cm 膨胀梯度，引导远离墙面；恢复硬阈值 253，
  不再把原始代价 199 以上的软区域提前封死。`cost_factor=0.8` 保留完整梯度。
- TEB 0.6.14 联合优化轨迹位置、方向和时间，允许原地转向。
  车体之外另有 6 cm 的**优化期望间隙**和 15 cm 软惩罚区；这些不是不可穿越的围墙，
  也不是对定位误差的绝对保证，最终仍检查 costmap 中的车体碰撞。
- 全局坐标为 `map`，局部滚动窗口为连续的 `odom`；控制 20 Hz、局部地图更新 10 Hz、
  地图可视化发布 2 Hz。降低发布频率不降低内部控制频率。
- 当前转向提速候选：前进上限 0.40 m/s、后退上限仍为 0.08 m/s、转向上限 1.20 rad/s；
  线/角加速度优化上限分别为 0.45 m/s²、1.20 rad/s²，终点朝向容差 0.12 rad（约 6.9°）。
  原平稳基线为 0.30 m/s、0.70 rad/s、0.35 m/s²、0.70 rad/s²；
  第一档为 0.36 m/s、0.90 rad/s、0.40 m/s²、0.90 rad/s²，用户现场反馈表现很好。
  第二档 0.40/1.00/0.45/1.00 是本轮前基线；本轮保持 AMCL 5 cm / 0.08 rad
  更新门槛与碰撞边界不变，实车转向提速效果仍需另行反馈。
  TEB 的加速度约束是优化项，不是电机闭环或指令加速度硬限幅器。
  当前 STM32 串口只输出前进和转向，故不启用横移。
- 转向和必要的短距离后退在规划器中完成，不增加独立恢复运动脚本。
  保留原有 move_base 清图/旋转恢复，不通过取消碰撞检查强行跑通。
- `local_planner:=dwa` 可显式切换同几何、同控制周期的诊断对照组；该配置未通过直角场景，不能称为已验收备用模式。
  不在 TEB 缺失时静默回退。本仓库包含 0.6.14 同版本源码及局部初始化补丁，
  需编译工作空间版本；不要仅依赖原系统包。来源和构建见
  [补丁说明](../teb_local_planner/README_SMARTPENSION.md)。

设计依据为 [TEB 0.6.14](https://github.com/rst-tu-dortmund/teb_local_planner/tree/0.6.14)
和 [navigation 1.14.9](https://github.com/ros-planning/navigation/tree/1.14.9)，
不是其他车或新版 ROS 的参数整包复制。

## 当前地图及任务入口

主入口默认加载包内 `maps/current-robot-20261024/mymap.yaml`，对应本次车端实测地图；不会覆盖地图文件。
启动其他地图须显式传 `map_file:=/绝对路径/地图.yaml`，并重新记录对应的路点。

先执行：

```bash
source ~/omniWheelCareRobot/rosCode/devel/setup.bash
```

| 功能 | 入口 | 与新逻辑的关系 |
| --- | --- | --- |
| 指导书任务十一，单点自主导航 | `roslaunch carebot_navigation ld_navigation.launch` | 默认 TEB；设初始位姿后用 2D Nav Goal 给目标 |
| 任务十二，多点和归位 | `roslaunch carebot_navigation multi_point_navigation.launch` | 相同导航栈加 `position_nav.py`；收到初始位姿后执行配置顺序，最后返回本次初始位置 |
| 手册原来的双终端方式 | 先 `ld_navigation.launch`，再 `rosrun carebot_navigation position_nav.py` | 相同后端；不要再同时启动上面的一体化多点入口 |
| 任务十四，综合任务 | `roslaunch carebot_navigation comprehensive_navigation.launch` | 原语音综合入口，待命后说“开启综合任务”：Q → A → 随机 B/C/D → HOME，保留家居和播报 |
| 语音前往 A/B/C/D/Q、归位 | `roslaunch carebot_navigation voice_navigation.launch` | 离线语音文本按正式路点配置转为同一 move_base 的目标；不重复启动底盘 |
| 任务十，建图 | `gmapping_slam.launch` | 不需要局部寻路控制器；不因优化导航而替换 SLAM 算法 |
| 任务七，语音前进/后退 | `xf_mic_asr_offline voice_init.launch` | 手动速度控制，不是路径规划；不能和自动导航争用控制权 |
| `amcl_ls01d_lidar.launch` / `amcl_rplidar_a2.launch` | 历史雷达硬件入口 | 共用 `move_base.launch`，因此规划器更新；其旧底盘/雷达/定位接线不是本车主入口，未做硬件验收 |
| `gmapping_rplidar_a2.launch` | 历史建图兼导航入口 | 共用新规划器；换雷达前仍需核对驱动和扫描话题 |
| `carebot_tasks` 巡逻/清扫、App 发目标 | move_base action 或 `/move_base_simple/goal` | 使用已启动的统一后端；示例的旧坐标不是本次地图路线 |
| `beifen.py`、`position_nav_competition.py`、`*.bak*` | 历史独立示例/快照 | 不被正式任务入口调用；不能把其中旧坐标、模拟播报当作已验证任务 |

SSH 不需要图形窗口时加 `start_rviz:=false`，RViz 单独打开。
不要另起第二套底盘、AMCL 或 move_base。
正式 `view_navigation.rviz` 已统一为 TEB 话题：单点、多点、综合和语音导航共用此视图。
按用户要求，默认显示原始 `/map`、全局彩色膨胀边界、激光、车体轮廓和路径；
局部代价层默认隐藏，必要时勾选 `Local Costmap - Debug`，避免两层颜色重复叠加。
保持 15 FPS，不打开 TF 和点云；边界是既有代价地图的显示，不改变规划器或碰撞检查。
默认视角聚焦本次测试区域；可自由缩放平移，不影响地图坐标或路点。
打开着的 RViz 可按 `Ctrl+O` 重载该配置，不必重启导航。

## 语音按点导航

当前已有 `ld_navigation.launch` 运行时，执行下面命令只接入语音识别和导航桥接，
不重复启动底盘、雷达、定位或 RViz：

```bash
source ~/omniWheelCareRobot/rosCode/devel/setup.bash
roslaunch carebot_navigation voice_navigation.launch start_navigation:=false
```

从零启动整套语音导航时，改用 `roslaunch carebot_navigation voice_navigation.launch`。
不要再额外运行 `xf_mic_asr_offline voice_init.launch` 或 `position_nav.py`；
自动多点路线与语音选点是两种目标来源，不要同时执行以免互相替换导航目标。
单独的旧 `voice_init.launch` 只有语音和底盘，不提供完整地图定位与路径规划。

在 RViz 设置真实初始位姿、等待约 4 秒且激光贴合后，用原唤醒词唤醒麦克风，
然后说以下任一命令。加入已有导航时可接收其本轮已发布的定位初始化完成消息，
不要求为了启用语音再重置已正确的定位。

| 说法 | 对应路点 |
| --- | --- |
| 前往A点 / 前往客厅 | A |
| 前往B点 / 前往书房 | B |
| 前往C点 / 前往厨房 | C |
| 前往D点 / 前往卧室 | D |
| 前往Q点 / 前往二维码点 | Q |
| 返回起点 / 回到初始点 / 前往起点 | HOME |

以上也支持“小车前往…”或“小车去…”说法。每次只执行所说的单个目标，不自动巡航或随机排序。
HOME 是当前路线中记录的固定归位坐标，不是听到命令时的位置。
新的点名会替换本桥接先前的目标；日志 `Voice navigation reached: ...` 表示 action 返回成功。
“小车停止”撤销本桥接目标；“小车前进/后退/左转/右转”等原手动控制仍保留。
不要在两秒手动运动指令尚未结束时直接切换语音导航，先说“小车停止”再选点。
未完成定位初始化时，桥接提示设置真实初始位姿，不发送目标。

识别语法是 `xf_mic_asr_offline/config/call.bnf`，点名解析来自 `/voice_words`，
坐标只读取 `config/position_nav_waypoints.yaml` 的 `voice_goals` 映射，不在语音包复制坐标。
旧 I/J/K 的 `/move_instruction` 接口保留；当前没有给旧编号猜配新房间，未配置时不会导航。
本轮只有 Python、BNF、YAML 和 launch 变动，无需 C++ 重编译；识别器下次启动会读取新语法。
测试说明：SDK 语法编译及隔离桥接通过不代表已完成麦克风实声识别和实车语音到达验收。

## 新地图的路点

`config/position_nav_waypoints.yaml` 是唯一正式路线配置。
旧 12 个点不再使用。已录入用户 2026-10-24 本轮记录的六个目标，保留原坐标精度。
按用户随后确认，六个停靠点现统一使用 HOME 的地图朝向 yaw=0；
书房 B 原记录的 -pi/2 已改为 0，仅改变终点朝向，不要求移动途中保持同一方向。
字母按用户提供的场地图对应房间，不按录入先后重新定义房间字母。

| 顺序 | 名称 | 含义 | x / y（m，表中简写） | yaw |
| --- | --- | --- | --- | --- |
| 1 | Q | 二维码停靠点 | 0.743333 / -0.083333 | 0 |
| 2 | A | 客厅、三个房间入口附近 | 1.236667 / -1.123333 | 0 |
| 3 | D | 卧室 | 2.556667 / 0.090000 | 0 |
| 4 | C | 厨房 | 2.583333 / -0.943333 | 0 |
| 5 | B | 书房 | 2.536667 / -1.883333 | 0 |
| 6 | HOME | 本轮记录的固定归位点 | -0.056667 / 0.103333 | 0 |

当前固定顺序为 `Q → A → D → C → B → HOME`。Q 只停靠，不扫描二维码；
未加入随机房间顺序、传感器、灯光或播报，全部 `task: none`；
语音映射为 `A:A`、`B:B`、`C:C`、`D:D`、`Q:Q`、`HOME:HOME`，与路线共用坐标。
`return_to_start: false` 是因为 HOME 已显式列在路线末尾，防止再追加一次启动位置。
HOME 是本轮记录的固定目标，**不是**每次启动时动态捕获的 AMCL 起始位姿。
多点和语音导航共用上述终点朝向；RViz 自由选点仍以所画箭头为目标朝向，不会被强行覆盖。
原系统版 TEB 0.6.14 在零平移原地调向时复现 `timediff<=0`；按用户授权，
现已纳入同版本源码，在退化路径初始化时提供正时间种子，不更换优化算法或跳过碰撞检查。
工作空间补丁编译后原地掉头通过，再测试旋转 1.2 rad/s、角加速度 1.2 rad/s²、
朝向容差 0.12 rad 的配置；最新隔离结果及实车验收边界见验证记录。
系统 TEB 包未升级或覆盖。提速是配置上限，不是保证任意场地都能达到的实际转速。
不能仅凭雷达 10 Hz 推导安全极限转速；实车仍需观察定位贴合和终点调整。
初始定位完成等待机制不变；若以后改用动态归位，应移除显式 HOME 并设 `return_to_start: true`。
配置在多点程序启动时读取，写入文件不会让当前运行的单点导航自动开始巡航。
已有导航后端运行时，可单独执行 `rosrun carebot_navigation position_nav.py`，再设置一次真实初始位姿；
没有后端时使用上面的 `multi_point_navigation.launch`，不要重复启动两套导航。

以后新增路点的格式示例（不是本轮真实坐标）：

```yaml
map_frame: map
return_to_start: true
waypoints:
  - name: room_sensor
    x: 1.23       # 示例占位，不是现场测量值
    y: 0.45
    yaw: 1.57    # 弧度；由现场所需停靠方向确定
    task: sensors
voice_goals:
  I: room_sensor
```

`task` 支持 `none`、`sensors`、`light`、`smoke`，保留原本服务话题。
只录入真正需要停靠/执行服务的位置，不再靠堆放许多终点来逼迫绕弯。
TEB 从全局路径内部提取间隔约 25 cm 的引导点，不要求车在这些引导点停下。
每个显式服务路点和最终归位仍会停车并满足方向容差；当前不是不停站巡航模式。
失败后只重试当前点，不再一路跳过并虚报任务完成。
记录坐标可在实际正确定位后读取 `rostopic echo -n 1 /amcl_pose`，
从四元数换算 yaw；不要把 RViz 画面上的像素坐标写入配置。
当前在第二档基础上仅提高转向并细化停靠朝向，不同时改动已验证的路径与车体尺寸。
旧档位的实车/合成结果不自动成为提速档位的验收结论，具体证据见验证记录。
按用户要求，本轮部署后停止主动调参，以当前代码和配置为冻结候选；
不自动继续提速、不自动覆盖现场配置。冻结标记不是 GitHub 已提交或实车已验收的证明。

综合任务还需要车端私有 `mijia_control/config/home_assistant.yaml`。
该文件含令牌，刻意不入 Git；缺失时普通导航照常运行，综合任务不能声称已就绪。
本轮不改变现有灯光、传感器、播报协议及凭据。
本次车端已从本车已有备份恢复该缺失文件，并确认认证读取接口返回 HTTP 200。

## 验证边界

2026-10-24 综合任务导航策略恢复：直行上限恢复 0.40 m/s、线加速度优化上限恢复
0.45 m/s²；转向保持 1.20 rad/s、1.20 rad/s²，圆形边界、定位参数及地图不变。
综合任务默认 `clear_costmaps_before_goal: false`、`navigation_stuck_timeout: 0.0`，
普通换点不清图，也不再由外层 10 秒计时抢先取消目标，保留 move_base 原有恢复。
语音唤起、随机房间顺序、服务动作和播报未改变；本节恢复时尚未改变定位就绪策略，
随后新增的固定 HOME 自动初始化见下节。
上文固定六点、`task: none` 指普通多点配置；语音综合任务由独立调度器执行随机房间及服务，
两者共用同一套导航后端，不要同时启动两个任务执行器。
当前车端只重载空闲的综合调度器，其余导航和服务节点未重启；无需重新编译。
隔离回归不代替恢复后的实车流畅度验收，仍需正常语音触发后观察。

## 综合任务一键启动与固定 HOME 初始化

2026-10-24 按用户确认：每轮启动前，将实车摆回正式 HOME，并保持与地图 yaw=0 一致的方向。
整套程序尚未运行时执行：

```bash
source ~/omniWheelCareRobot/rosCode/devel/setup.bash
roslaunch carebot_navigation comprehensive_navigation.launch
```

程序待命后，用原唤醒词唤醒，再说“开启综合任务”。不再需要手工设置 2D Pose Estimate：
调度器从唯一的路点配置读取 HOME，发布一次初始位姿，等待本轮静止 AMCL 更新完成，
刷新一次旧代价层，然后执行 Q → A → 随机 B/C/D → HOME，原传感器、灯光和播报保留。
静止初始化需要几秒，不等于听到回答后立即起步；普通换点不重复清图。

自动 HOME 仅适用于这套综合调度器，不会将普通语音单点、多点任务的初始位置强制改为 HOME。
`auto_initialize_home:=false` 可关闭此行为，恢复原定位处理；需要手动定位门槛时同时传
`require_localization_ready:=true`。自动模式以本轮请求时间戳核对就绪消息，旧的 latched
消息不能放行；默认 15 秒未完成则中止本轮，不发送导航目标。
实车不在 HOME 或朝向不同的时候，不要使用默认一键模式。

[FACT] 修改已加载到当前车端的空闲综合调度器，无需 C++ 重编译；其余 15 个导航、语音和家居
节点 PID 未变，地图、定位和寻路配置、路点、私有家居配置及语音语法未变。
[FACT] 四项消息归属单元测试、24 项配置回归、正常全流程及定位超时隔离测试通过。
[UNKNOWN] 当前一键自动定位后的真实语音和整条路线，仍待用户现场验收；部署未发送真实任务目标。

`tests/navigation_simulation.py` 使用已安装的真实 move_base/TEB 插件，
在专用 master `127.0.0.1:11329` 下发布合成地图、TF 和理想里程计。
不加载底盘/雷达驱动，速度只进入 `/navigation_test/cmd_vel`。
覆盖朝墙起步、60 cm 通道、70 cm 直角通道；检查到达、圆形碰撞距离及速度上限。
它不能证明真实摩擦力、打滑、IMU、雷达外参、定位误差或实车流畅度。

```bash
ROS_MASTER_URI=http://127.0.0.1:11329 python2.7 \
  $(rospack find carebot_navigation)/tests/navigation_simulation.py --scenario wall_turn
```

还支持 `--scenario corridor`、`--scenario corner` 和 `--planner dwa`。
新增 `--scenario turn_in_place`、`--scenario short_turn` 检查原地掉头和短距离调向；
可用 `--goal-yaw 0` 检查转弯后统一停靠朝向。原系统版原地调向失败记录保留，
补丁结果另行记录；测试会核对 move_base 实际映射的插件库路径和 SHA256。
可附加 `--pose-noise 0.015` 测试有界位姿扰动。
已执行的结果和未完成的验收项目见 [验证记录](tests/VALIDATION.md)。
实车验收应在有人现场观察时，先单点转向及窄通道，再多点服务及归位；
比较实际碰墙、停顿、反复换向和到达时间，而非只看 RViz 路线好不好看。
