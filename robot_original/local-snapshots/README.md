# 本地 ROS 历史快照

这些文件来自本机此前留存的工作区备份。它们补充了当前主快照中没有的源码状态；请作为历史恢复点使用，不要直接覆盖当前开发树。

| 文件 | 来源状态 | 与主快照的关系 |
| --- | --- | --- |
| `fuwu250627-branch-f76be1b.zip` | `ubuntu16.04_x64_kinetic`，提交 `f76be1b` | 与主快照提交号相同，但源码/地图文件有独有差异；比较到 49 个不同文件和 112 个仅此快照有的路径。 |
| `src-workspace-master-0314b27.tar.gz` | `master`，提交 `0314b27` | 独立的 `src/` 工作区快照，包含 `test6` 地图和语音包。 |
| `fuwu-workspace-kinetic-devel-5ce92b7.tar.gz` | `kinetic-devel`，提交 `5ce92b7` | 较早的完整工作区快照；该提交不在本机当前主工程 Git 对象中。原始 `.tar` 与此 gzip 包解压后 SHA-256 相同，因此只保留压缩版。 |

完整性校验值见 `manifest.json`。这些历史包保留了当时的 voice 代码和运行配置；它们没有合并进当前 `robot_modules` 源码树。请限制仓库访问权限。
