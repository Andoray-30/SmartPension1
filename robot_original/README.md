# 小车源码基线备份

`car-192.168.8.169-2026-09-26/` 中的两个压缩包分别是小车上的
`/home/ub/omniWheelCareRobot` 和 `/home/ub/ros_voice_system` 的完整目录，
包含未提交改动及各自的 Git 元数据。`manifest.json` 记录 SHA-256 和文件数量。

压缩包通过 Git LFS 存放。克隆仓库后先运行 `git lfs pull`，再用
`Get-FileHash <压缩包> -Algorithm SHA256` 与清单核对。归档包含现有配置和
可能的访问令牌，只能保存在受控的私有仓库中。恢复时先在本地解压、比较，
确认目标机器和目标目录后再人工部署；不要直接覆盖运行中的小车目录。
