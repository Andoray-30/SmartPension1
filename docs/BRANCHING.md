# SmartPension 分支地图与协作规则

本页是分支用途和命名的统一说明。GitHub 提交、车上归档和小车当前运行的文件是不同状态；合并或切换分支不会自动部署到小车。

## 当前远端分支

| 分支 | 用途 | 进度与处理方式 |
| --- | --- | --- |
| `main` | 协作源码与文档的开发基线 | 已含语音模块、雷达 TF 修复、Python 2 启动修复；十点航点未合入 |
| `backup/current-robot-20260926` | 2026-09-26 05:34 的两套主工程快照 | 建图后、十点导航调整前；归档说明在 `robot_original/car-current-2026-09-26-2129Z/README.md`；冻结 |
| `fix/autonomous-navigation-launch` | 自主导航实验 | 含十个 map 航点和启动调整；完整十点路线未验收 |
| `backup/modified-v1-20260926` | 2026-09-26 15:08—15:20 的 11 份实车归档 | 修改后第一版；用户确认单点导航，十点路线未确认；标签 `modified-v1-20260926`；冻结 |

最早的语音调试前目录归档位于提交 `9611723` 的 `robot_original/`，它不是独立分支，也不是出厂镜像。GitHub 页面中的 Your branches 与 Active branches 会重复列出同一分支。

`ahead` / `behind` 统计双方独有的提交，不是文件数量或功能完成度。备份分支冻结后，随着 `main` 前进而显示 behind 是正常现象；不要为清零而合并归档。

## 命名规则

名称使用小写英文字母、数字和连字符。一条开发分支处理一项工作；除备份外不在名称中加日期。

| 前缀 | 用途 | 示例 |
| --- | --- | --- |
| `feat/` | 新功能或任务实现 | `feat/navigation-waypoints` |
| `fix/` | 已定位故障的修复 | `fix/voice-sdk-loading` |
| `docs/` | 文档及协作说明 | `docs/branch-guide` |
| `chore/` | 不改变功能的维护 | `chore/ros-build-config` |
| `backup/` | 定点实车归档 | `backup/robot-20260926-1530` |

现有名称保留，不为命名统一而重写历史。新增备份应写明采集日期、时间和范围。

## 开发与合并

1. 确认工作区干净，更新 `main`，再开短期分支：

   ```powershell
   git switch main
   git pull --ff-only origin main
   git switch -c feat/navigation-waypoints
   ```

2. 只提交该任务需要的源码和文档。PR 写清目标、文件、验证结果、是否部署到小车、限制及回滚入口。没有实测的功能标为未验证。
3. 审查通过后合入 `main`，再清理已合并的短期分支。不要对共享分支强制推送，也不要用 `reset --hard` 代替回滚。
4. 新工作从最新 `main` 开始，不从 `backup/*` 分叉。需要导航实验中的十点航点时，只引入所需改动，并复核 `main` 已有的雷达 TF 修复。

## README 与归档

- `main` 的根 README 和本页维护当前规则。实验分支可有自己的根 README，写明独有改动、测试结果和限制。
- 备份分支的快照目录已有专属 README、`manifest.json` 和归档。它们记录的是采集当时的状态；备份完成后保持分支和标签不变。后续解释更新在 `main` 的本页。
- 新备份必须记录来源目录、采集时间、文件清单、SHA-256、Git LFS 上传与取回校验、未覆盖范围。删除车上原副本前，先验证异机取回。
- `robot_original/` 的压缩包记录当时的实车目录；`robot_modules/` 是整理后的协作源码。两处文件不保证逐项一致。归档可能包含密钥，私有仓库访问范围应受控。

## 小车部署记录

GitHub 的合并不等于部署。每次部署应另记目标设备、来源提交或归档、实际替换的文件、测试结果和恢复入口。IP 会变化，不用它充当设备身份或版本号。实车结论分别标记为 `[DOC]`、`[FACT]`、`[INFER]` 或 `[UNKNOWN]`。

注意：V1 的 `file-differences.json` 显示语音资源和配置的改动位于主工程的 `robot_voice`、`xf_mic_asr_offline`；独立的 `ros_voice_system` 文件内容与最早快照相同。恢复独立目录不能证明主工程语音代码已经回档。
