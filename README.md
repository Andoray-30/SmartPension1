# SmartPension 养老智能服务机器人

本仓库保存养老智能服务机器人项目资料、源码基线备份，并作为后续协作开发的入口。小车由多队伍共用；**提交到仓库不等于部署到小车**。

> `main` 是协作源码入口；`robot_original/` 保存按时间采集的小车目录归档。仓库提交和小车当前运行文件是不同状态。

## 2026-10-24 导航优化说明

语音综合任务已增加固定 HOME 自动定位：每次把车摆回记录的 HOME、方向保持一致，
启动 `roslaunch carebot_navigation comprehensive_navigation.launch` 后，唤醒并说“开启综合任务”，
程序会自动完成几秒静止定位，再执行原来的随机房间、传感器、灯光和播报流程，
不需要再点 2D Pose Estimate。当前车端已加载，隔离回归通过；真实一键流程待现场验收。
这不是 GitHub 已提交或推送的声明。细节见导航包 README 的“一键启动与固定 HOME 初始化”。

本轮工作区和车端导航已统一为圆形车体模型、GlobalPlanner + TEB，修复初始定位未收敛及旧代价层残留的初始化流程，
并统一单点、多点、归位、综合任务和语音目标入口。用户实测反馈此前整图导航平稳流畅；
本轮六点停靠统一为 HOME 朝向，另修复同版本 TEB 0.6.14 原地调向的零时间初始化，
转向上限候选由 1.0 提至 1.2 rad/s，实车提速表现仍待反馈。源码构建需包含仓库内 TEB 补丁包。

完整算法、任务对应表、启动命令及新地图路点格式见[导航说明](robot_modules/omniWheelCareRobot/rosCode/src/carebot_navigation/README.md)，
已执行结果与验证边界见[验证记录](robot_modules/omniWheelCareRobot/rosCode/src/carebot_navigation/tests/VALIDATION.md)。
旧 12 个点按要求删除，新地图已录入本轮六点路线 `Q→A→D→C→B→HOME`（房间字母对应场地图）；支持语音“前往A/B/C/D/Q点”或“返回起点”选择单点，坐标与路线共用。普通多点不扫码、不随机、不触发服务动作；车端新增的语音综合入口按“开启综合任务”执行 Q→A→随机房间→HOME，并保留服务及播报。本轮恢复导航平稳档，不回退这些综合功能，也不代表已提交或推送 GitHub。

## 仓库内容

| 路径 | 用途 |
| --- | --- |
| `文档/` | 竞赛资料、使用说明和教学笔记 |
| `robot_modules/` | 已整理的 ROS 工程、地图、视觉和平台相关源码资料 |
| `robot_original/` | 小车源码快照、校验清单与恢复说明 |
| `docs/BRANCHING.md` | 分支用途、命名、合并及归档规则 |
| `README.md` | 协作与回滚入口 |

本次功能目录和调试记录见 [ROS 工程总览](robot_modules/omniWheelCareRobot/README.md)、
[Home Assistant 接入](robot_modules/omniWheelCareRobot/rosCode/src/mijia_control/README.md)、
[串口物联网模块](robot_modules/omniWheelCareRobot/rosCode/src/iot_modules/README.md)、
[统一语音播报](robot_modules/omniWheelCareRobot/rosCode/src/robot_voice/README.md)
和[本轮整理记录](docs/2026-10-24-feature-inventory.md)。

## 分支用途

| 分支 | 作用 | 当前边界 |
| --- | --- | --- |
| `main` | 当前协作和恢复入口 | 本轮审阅开始时 `origin/main` 为 `976880b`；本地改动尚未推送 |
| `backup/current-robot-20261003` | 今天测试开始前的小车快照 | `2bc7cf4`；用于把小车恢复到本轮测试前状态；冻结 |
| `backup/current-robot-20260926` | 更早的小车源码快照 | 冻结，仅作历史恢复点 |
| `backup/modified-v1-20260926` | 更早的修改后第一版 | 冻结，仅作历史恢复点 |

当前远端只保留 `main` 和 `backup/*`；不长期保留语音、导航或地图测试分支。`ahead` / `behind` 是提交数量，不是功能进度。详细规则见[分支管理说明](docs/BRANCHING.md)。

### 两个关键版本

- `main` 的历史基线：多点导航、传感器读取、灯光控制和语音功能的历史整合版本；本地本轮整理内容待审阅后再上传。
- `backup/current-robot-20261003` 的 `2bc7cf4`：当天开始一系列测试前的小车版本。恢复小车时使用此分支，不要把 `main` 自动部署回小车。

`main` 中保留的是无凭据的源码、配置模板、地图和必要运行产物；真实 Home Assistant 配置、令牌、SSH 密钥、ROS 日志和缓存不提交。完整的当前小车原始归档仅保存在备份操作者的本地受保护目录。

源码基线是提交 [`9611723`](https://github.com/Andoray-30/SmartPension1/commit/9611723309bd56424f5e5b3a0516df7566c36b01) 中的 `robot_original/car-192.168.8.169-2026-09-26/`：

- `main-project.tar.gz`：备份时的 `/home/ub/omniWheelCareRobot`。
- `voice-system.tar.gz`：备份时的 `/home/ub/ros_voice_system`。
- `manifest.json`：两个归档的 SHA-256、大小和条目数。

压缩包保留了当时的未提交改动、各自的 `.git`、构建产物及运行配置，通过 Git LFS 存储。它们**不是整机镜像**，不包含操作系统、其他目录或小车后来的改动。目录名里的 IP 仅标识备份来源，不代表当前地址。清单中的“Keep local only”是生成时的旧提示；本快照已按项目负责人的要求存放在此私有仓库。

## 协作方式

1. 获取私有仓库权限，安装 Git 与 Git LFS，克隆仓库：

   ```powershell
   git clone https://github.com/Andoray-30/SmartPension1.git
   cd SmartPension1
   git status
   ```

2. 先同步 `main`，再为短期工作创建分支，例如 `git switch -c feat/voice-debug`。验证完成后合并回 `main`，随后删除短期分支；遵守[分支管理说明](docs/BRANCHING.md)。
3. 日常源码修改优先在 `robot_modules/` 的对应工程内进行。`robot_original/` 是历史归档，不直接改写或合并进 `main`。归档可能含第三方代码和运行密钥；不要整包解压后重新提交，也不要把日志、私钥或新令牌放进普通源码提交。

本地仓库是正式开发源，远端共享小车默认只读。未经现场负责人明确许可，不在小车上改源码、安装软件、启动节点或动车。连接时使用已配置的 `ssh smartpension`，不要把历史 IP 当成固定地址。

## 回滚

先判断要恢复的是 **Git 中的提交**，还是 **小车上的文件**；前者不会自动完成后者。

### 拉取当前测试完成版

```powershell
git clone https://github.com/Andoray-30/SmartPension1.git
cd SmartPension1
git switch main
git pull --ff-only origin main
git show -s --oneline HEAD
```

使用 `git show -s --oneline HEAD` 核对实际获取的版本。Git 拉取只更新本地仓库，不会修改小车。

### 取出今天测试前的小车版本

```powershell
git switch --detach backup/current-robot-20261003
git show -s --oneline HEAD
```

应看到提交 `2bc7cf4 Back up current robot before restoring formal main code`。这是恢复小车本轮测试前状态的来源。部署前必须停止相关 ROS 节点、核对目标文件清单并另存当前小车状态；不能在小车目录里直接执行 `git pull` 或整目录覆盖。

### 从当前版本恢复小车

恢复流程应在 Linux/SSH 环境中完成：

1. 确认小车身份和当前使用者，停止相关 ROS launch。
2. 从目标 Git 提交导出 `robot_modules/omniWheelCareRobot/` 的源码和运行资源。
3. 先把小车当前目录另存为临时回滚包。
4. 按文件清单恢复源码、地图和配置；真实令牌只在小车本地补回。
5. 重新编译工作空间，检查启动文件解析和关键话题后再启动功能。

恢复到小车是部署动作，不会由 `git switch` 自动完成；任何部署都必须保留可回退的现场快照。

### 撤销错误的仓库提交

对尚未部署到小车的单个普通提交，从最新 `main` 建修复分支并生成反向提交，然后发起 PR：

```powershell
git switch main
git pull --ff-only
git switch -c revert/voice-fix
git revert <错误提交的哈希>
git push -u origin HEAD
```

合并提交或相互依赖的多个提交，需先确定回退范围，不能机械套用单提交命令。不要对共享分支 `reset --hard` 或强制推送。

### 取回小车源码基线

用**新的目录**检出基线，避免覆盖正在开发的工作区：

```powershell
git clone https://github.com/Andoray-30/SmartPension1.git SmartPension-restore
cd SmartPension-restore
git switch --detach 9611723
git lfs pull
```

接着在 PowerShell 中校验两份归档；若报错，停止解压和部署：

```powershell
$backup = 'robot_original/car-192.168.8.169-2026-09-26'
$manifest = Get-Content (Join-Path $backup 'manifest.json') -Raw | ConvertFrom-Json
foreach ($item in $manifest.archives) {
    $file = Join-Path $backup $item.archive
    $actual = (Get-FileHash $file -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $item.sha256) { throw "校验失败: $file" }
    Write-Host "校验通过: $file"
}
```

在独立目录解压并比较，**不要直接覆盖当前仓库或小车工程**。如需保留 Linux 权限和符号链接，在 Linux 开发环境的仓库根目录执行：

```bash
mkdir -p ~/smartpension-restore-20260926
tar -xzf robot_original/car-192.168.8.169-2026-09-26/main-project.tar.gz -C ~/smartpension-restore-20260926
tar -xzf robot_original/car-192.168.8.169-2026-09-26/voice-system.tar.gz -C ~/smartpension-restore-20260926
```

解压后得到 `omniWheelCareRobot/` 和 `ros_voice_system/`，各自带原有 `.git`。先与故障版本逐项比较，列出要恢复的文件、配置和依赖。**恢复到小车是另一个需要明确授权的部署阶段**：确认当前设备身份，协调其他使用者，另存现场状态，再按审查过的清单部署、验证。不要整目录覆盖，也不要以为 `git switch` 已经使小车回滚。

## 安全与限制

归档包含原始运行配置，可能带访问令牌。仓库须保持私有，只授予需要的协作者权限；不要在 Issue、PR 或聊天里粘贴凭据。可见性或成员范围变化时，应重新评估并轮换相关凭据。

基线仅反映 **2026-09-26 当时** 的文件，不保证与之后的硬件、系统依赖或传感器配置兼容。真实小车结论请标注 `[DOC]` 文档、`[FACT]` 当前设备实测、`[INFER]` 源码/配置推断或 `[UNKNOWN]` 待确认。
