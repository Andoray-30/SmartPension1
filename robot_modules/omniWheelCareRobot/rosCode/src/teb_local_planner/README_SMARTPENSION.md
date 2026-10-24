# SmartPension 同版本 TEB 补丁

上游：TU Dortmund `rst-tu-dortmund/teb_local_planner`，标签 **0.6.14**。
保留上游 BSD 版权和许可；不升级系统安装包。下载来源：
https://github.com/rst-tu-dortmund/teb_local_planner/tree/0.6.14

原始标签 ZIP SHA256：`cf9cc83d8118bcd4f5257b210453f2498808d7844b11e3130e6243f7c46c8c2f`。

## 局部修改

`src/timed_elastic_band.cpp` 的两个路径初始化入口原本仅用平移距离估算时间。
位置重合但朝向不同，会生成零时间间隔；隔离 move_base 测试中出现
`timediff<=0 is invalid`，原地掉头失败。

补丁仅在初始时间非有限或不大于 `1e-9` 秒时使用上游已有的 `0.1` 秒默认种子。
正常平移路径的时间估计不变；后续仍由同一 TEB 优化器处理速度、加速度和障碍约束。
没有跳过碰撞检查，没有新增直接驱动底盘的调向控制器。

`test/test_initialization.cpp` 回归两个入口的原地旋转、完全重合路径和正常平移。
`CMakeLists.txt` 在 `CATKIN_ENABLE_TESTING` 下注册测试。
同时在 UNIX 配置阶段恢复动态参数生成脚本的用户执行位，避免 Windows ZIP/同步后
出现 `Permission denied`；脚本文本使用仓库既有的 LF 规则。

## 构建与验证

在已配置 ROS Kinetic 依赖的工作空间内运行：

```bash
source /opt/ros/kinetic/setup.bash
catkin_make --pkg teb_local_planner -j2
catkin_make run_tests_teb_local_planner -j2
source devel/setup.bash
rospack find teb_local_planner
```

最后一条应指向工作空间源码包，而不是 `/opt/ros/kinetic/share`。
导航隔离测试在独立 master `11329` 运行，并将速度输出重映射至测试话题。
具体结果记录于 `carebot_navigation/tests/VALIDATION.md`；不等同于实车转速验收。

如需恢复系统版，停掉导航，使用不含此包的干净构建工作空间并重新 source；
不要只删除源码却继续使用旧 devel 中的插件库。系统安装包始终保留。
