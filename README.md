# SmartPension 养老智能服务机器人

本仓库保存养老智能服务机器人项目资料、源码基线备份，并作为后续协作开发的入口。小车由多队伍共用；**提交到仓库不等于部署到小车**。

> 当前仓库主要是文档和一次完整源码归档，尚未整理出可直接逐文件协作的 ROS 源码树。归档用于灾备与回滚，不适合日常反复修改、重新打包。

## 仓库内容

| 路径 | 用途 |
| --- | --- |
| `文档/` | 竞赛资料、使用说明和教学笔记 |
| `robot_original/` | 小车源码快照、校验清单与恢复说明 |
| `README.md` | 协作与回滚入口 |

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

2. 从最新 `main` 为每项工作建独立分支，例如 `git switch -c feat/voice-debug`，提交后发起 PR，审查通过再合并。不要直接改写基线归档；不要把日志、私钥或新生成的令牌放进普通代码提交。
3. 日常源码协作应先通过单独的 PR 确定源码目录、依赖和配置模板，再从归档中整理需要维护的文件。归档可能包含第三方代码和运行密钥，不应不经检查就整包解压后再次提交。

本地仓库是正式开发源，远端共享小车默认只读。未经现场负责人明确许可，不在小车上改源码、安装软件、启动节点或动车。连接时使用已配置的 `ssh smartpension`，不要把历史 IP 当成固定地址。

## 回滚

先判断要恢复的是 **Git 中的提交**，还是 **小车上的文件**；前者不会自动完成后者。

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
