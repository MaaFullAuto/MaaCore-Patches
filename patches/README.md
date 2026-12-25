# MaaCore 薄补丁集规则

本目录按文件名字典序存放基于上游 `MaaAssistantArknights`（版本号见根目录 `upstream-tag.txt`）的个人补丁，命名遵循 `0001-<简短英文描述>.patch`、`0002-...patch`。

## 硬性边界

1. **仅修改 `src/MaaCore/` 下的文件**。构建脚本默认会检查每个补丁涉及的路径，若触及 `src/MaaCore/` 之外的目录将直接拒绝（除非显式传入 `-AllowNonCorePaths`）。
2. **禁止修改 `resource/`**。活动关卡、干员数据与识别模板全部交由 MAA Full Auto 沿用官方自动更新与热更新，避免新版本资源漂移导致维护爆炸。
3. **禁止修改 `src/MaaWpfGui/`、安装器或更新器**。本仓库只构建无 GUI 的原生 `MaaCore.dll` 及其运行库。
4. **上游合入即删**。当某个修复或特性进入上游稳定版并升级 `upstream-tag.txt` 后，直接删除对应补丁文件。

## 当前补丁清单（基于 `v6.23.5`）

| 补丁 | 作用 | 上游合入后处理 |
| --- | --- | --- |
| `0001-assistant-clear-running-before-terminal-callback.patch` | 终态回调（`AllTasksCompleted` / `TaskChainStopped`）前清空 `m_running`/`m_thread_idle` 并去掉完成后误等 `task_delay` 的窗口 | 上游修复即删 |
| `0002-startup-taskid-and-process-full-task.patch` | 修复 `StartUpTask` 子任务 `taskid: 0`、补充 `StartUpStage` 回调，并在 `ProcessTask` 回调补充未截断的 `full_task` | 上游修复即删 |
| `0003-templ-resource-win-long-paths.patch` | Windows `TemplResource` 扫描与读图支持 `\\?\` 长路径（突破 260 字符 `MAX_PATH`） | 上游修复即删 |
| `0005-event-shop-structured-result-and-error.patch` | 修复 `EventShopTaskPlugin` 20 次静默重试与计数偏移、支持空黑名单、输出 `EventShopResult` 结构化结果，并通过 `ProcessTask::mark_failed()` 将插件错误传播到 `TaskChainError` | 上游合入即删 |
| `0006-fight-structured-callbacks.patch` | `FightTask` 输出 `FightStopped`、`UseStone` 回调，补全单次结算 `StageDrops.cur_times`（不影响企鹅物流上传），并在 `StageDropsImageAnalyzer` 内存合成 1★ 模板与暴露 `is_adverse()` | 上游合入即删 |
| `0007-infrast-originium-shard-recipe.patch` | `Infrast` 原生支持 `originium_shard_recipe`（`Orirock`/`Device`）并输出 `OriginiumShardRecipeSelected` / `OriginiumShardRecipeFailed` 回调 | 上游合入即删 |
| `0008-copilot-auto-restart-and-battle-result.patch` | `Copilot` 可选 `auto_restart` / `auto_restart_times` 漏怪检测与结算前撤退重开（对齐上游 PR #17535 协议）、`wait_for_result` 及 `CopilotBattleResult`（含胜负/星级/磨难）回调 | 上游合入 PR #17535 及结果回调后即删 |
| `0009-sss-native-formation.patch` | `SSSCopilot` 启用原生 `BattleFormationTask`（支持 `formation` / `formation_opers` / `ignore_requirements` 参数、保全顶部快捷编队入口与 `SSSTeamConfirm` 衔接） | 上游支持保全自动编队后即删 |
| `0010-event-shop-unlimited-item.patch` | `EventShopTaskPlugin` 支持可选 `unlimited_item` 参数，有限池清空后放宽扫描 ROI 校验无限标志并循环拉满兑换指定无限池商品至余额不足 | 上游支持无限池清仓后即删 |
| `0011-account-switch-verify-selected-account.patch` | `AccountSwitchTask` 点击账号行可见部分的中心，点选后复核输入框，最多尝试 3 次。未确认目标账号时禁止登录，登录任务成功后才发送 `AccountSwitch` 回调 | 上游修复即删 |

## 生成与维护补丁

1. 先运行一次 `scripts/build-core.ps1 -PrepareOnly`（或完整构建），脚本会在 `work/maa` 准备好对应上游 tag 并打好现有补丁。
2. 在 `work/maa/src/MaaCore/` 内修改代码并测试通过后，在 `work/maa` 里提交一个清晰的本地 commit，或直接保持工作区改动。
3. 在仓库根目录执行：
   ```powershell
   .\scripts\create-patch.ps1 -Name fix-copilot-leak
   ```
   脚本会自动计算下一个序号并导出 `patches/000N-fix-copilot-leak.patch`，同时校验只触及 `src/MaaCore/`。
4. 升级上游版本时：修改 `upstream-tag.txt`（及必要时的 `maaframework-tag.txt`），重新运行 `.\scripts\build-core.ps1 -CleanWork`，解决冲突后用 `create-patch.ps1` 重新导出补丁。
