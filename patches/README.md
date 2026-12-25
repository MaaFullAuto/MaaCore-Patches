# MaaCore 薄补丁集规则与契约手册

本目录按编号顺序存放基于上游 `MaaAssistantArknights`（版本号见根目录 [`upstream-tag.txt`](../upstream-tag.txt)）的 `src/MaaCore/` 补丁。

- **结构化清单**：[`patches.toml`](patches.toml) 为唯一事实源，记录每个补丁的编号、分类、补丁间依赖、上游 PR / Issue 编号、删除条件与能力门禁。
- **自动校验**：`python scripts/validate_patches.py --check-readme` 在本地构建与 CI 中强校验 `patches/*.patch`、`patches/patches.toml` 与本手册三者严格一致。
- **上游 PR 追踪**：`.github/workflows/track-upstream.yml` 每日跟踪上游发版时，会自动查询 `patches.toml` 中登记的 `upstream_prs` 是否已合入，并在升级 PR / 冲突 Issue 中提示评估删补丁。

## 硬性边界

1. **仅修改 `src/MaaCore/` 下的文件**。校验与构建脚本默认拒绝任何触及 `src/MaaCore/` 之外路径的补丁（除非显式传入 `--allow-non-core-paths`）。
2. **禁止修改 `resource/`**。关卡、干员数据与识别模板完全交由 MAA Full Auto 走官方基础资源与热更新通道。
3. **禁止修改 GUI / 更新器 / 安装器**。本仓库只构建无 GUI 的原生共享库（`MaaCore.dll` / `libMaaCore.so` / `libMaaCore.dylib`）及其运行库与控制单元。
4. **平台代码必须隔离**。任何 OS 特定代码（如 Windows 长路径 API）必须用 `#ifdef _WIN32` 隔离并在 `#else` 保持标准 C++ 直通，避免破坏 Linux/macOS 编译。
5. **上游合入即删**。当对应修复或协议进入上游稳定版并升级 `upstream-tag.txt` 后，直接删除 `.patch` 文件并同步清理 `patches.toml` 与本手册对应小节。

---

## 当前补丁总表（基线：`v6.23.5`）

> 补丁间依赖：`0008` 依赖 `0006`（调用其公开的 `analyze_stars()` 与 `is_adverse()`）；`0010` 依赖 `0005`（在其新增的 `EventShopTaskPlugin` 流程与 `EventShopResult` 上扩展）。

| 编号 | 补丁文件 | 分类 | 依赖 | 上游 PR / 状态 | 主仓能力门禁 | 删除条件 |
| --- | --- | --- | --- | --- | --- | --- |
| `0001` | `0001-assistant-clear-running-before-terminal-callback.patch` | `bugfix` | — | 未提交 (`unsubmitted`) | 无（通用修复） | 上游终态回调前清 `m_running`/`m_thread_idle` 并跳过空队列 `task_delay` |
| `0002` | `0002-startup-taskid-and-process-full-task.patch` | `mixed` | — | 未提交 (`unsubmitted`) | 无（`patched_core` 增强） | 上游传播 `StartUpTask` `task_id`、发射 `StartUpStage` 并保留 `full_task` |
| `0003` | `0003-templ-resource-win-long-paths.patch` | `bugfix` | — | 未提交 (`unsubmitted`) | 无（Windows 长路径修复） | 上游 `TemplResource` 在 Windows 支持 `\\?\` 长路径扫描与读图 |
| `0005` | `0005-event-shop-structured-result-and-error.patch` | `mixed` | — | 未提交 (`unsubmitted`) | `structured_event_shop` | 上游支持空黑名单无 20 次静默重试、发射 `EventShopResult` 且传播失败 |
| `0006` | `0006-fight-structured-callbacks.patch` | `mixed` | — | 未提交 (`unsubmitted`) | `structured_fight_callbacks` | 上游发射 `FightStopped`/`UseStone`、补全 `cur_times` 且支持 1★/磨难识别 |
| `0007` | `0007-infrast-originium-shard-recipe.patch` | `mixed` | — | 未提交 (`unsubmitted`) | `originium_shard_recipe` | 上游 `Infrast` 支持 `originium_shard_recipe` 及选配方结构化回调 |
| `0008` | `0008-copilot-auto-restart-and-battle-result.patch` | `mixed` | `0006` | [PR #17535](https://github.com/MaaAssistantArknights/MaaAssistantArknights/pull/17535) (`open`) | `copilot_auto_restart`、`copilot_battle_result` | 上游合并 PR #17535 并支持 `wait_for_result` + `CopilotBattleResult` |
| `0009` | `0009-sss-native-formation.patch` | `upstream-feature` | — | 未提交 (`unsubmitted`) | `sss_formation` | 上游 `SSSCopilot` 启用原生编队（`formation`/`formation_opers`/`SSSTeamConfirm`） |
| `0010` | `0010-event-shop-unlimited-item.patch` | `mixed` | `0005` | 未提交 (`unsubmitted`) | `structured_event_shop` | 上游 `EventShopTaskPlugin` 支持 `unlimited_item` 无限池清仓 |
| `0011` | `0011-account-switch-verify-selected-account.patch` | `bugfix` | — | 未提交 (`unsubmitted`) | 无（切号准确性修复） | 上游 `AccountSwitchTask` 修复列表遮挡误判、可见中心点击与登录前复核 |

---

## 逐补丁契约详情

### 0001 — 终态回调前清空运行态并消除空队列尾延迟

- **文件**：`0001-assistant-clear-running-before-terminal-callback.patch`
- **分类 / 依赖**：`bugfix` / 无
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `Assistant::working_proc()` 在发送 `AllTasksCompleted` / `TaskChainStopped` 之前清空 `m_running` / `m_thread_idle` 并释放 `m_mutex`，且 `m_tasks_list` 为空时不再进入 `task_delay` 等待。
- **改动文件**：`src/MaaCore/Assistant.cpp`
- **补丁后契约**：
  - **参数 / 回调格式**：无新增参数或回调字段，调整现有 `AllTasksCompleted`（`3`）与 `TaskChainStopped`（`10004`）的触发时机与状态一致性。
  - **行为变化**：
    - 当 `m_thread_idle` 置位（正常停止、异常停止或 `task_delay` 等待期间停止）或 `m_tasks_list.empty()` 时，先清理 `finished_tasks`、置 `m_running = false`（队列空时同步置 `m_thread_idle = true`）并解锁 `m_mutex`，再调用 `append_callback(...)`。
    - `m_tasks_list.empty()` 发送 `AllTasksCompleted` 后直接 `continue`，不再白等一轮 `task_delay`。
- **主仓消费**：`planner-runtime/src/core.rs`（`CallbackSink::task_pending` / `execute_with_session`）与 `core_extensions.rs`；主仓仍保留 100 ms 兜底轮询以兼容未打补丁的官方 Core。

---

### 0002 — StartUpTask 子任务 task_id 传播、阶段回调与完整节点名

- **文件**：`0002-startup-taskid-and-process-full-task.patch`
- **分类 / 依赖**：`mixed`（`bugfix` + `protocol-extension`） / 无
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `StartUpTask` 向子任务传播 `task_id`、发射 `StartUpStage` 回调，且 `ProcessTask` 回调保留未截断前缀的 `details.full_task`。
- **改动文件**：`src/MaaCore/Task/Interface/StartUpTask.{h,cpp}`、`src/MaaCore/Task/ProcessTask.cpp`
- **补丁后契约**：
  - **行为修复**：`StartUpTask` 重写 `set_task_id(int)` 并在 `run()` 顶部将 `m_task_id` 同步给 `m_start_game_task_ptr`、`m_start_up_task_ptr`、`m_account_switch_task_ptr`，消除子任务回调 `taskid == 0`。
  - **新增回调**（`SubTaskExtraInfo` `20003`，`what = "StartUpStage"`）：
    - `details.stage`：`"start_game"` | `"account_switch"` | `"login_navigation"` | `"restart_game"`
    - `details.attempt`（可选 `int`，重启循环中为 `1..=MaxRestartAttempts`）
    - `details.max_attempts`（可选 `int`，等于 `MaxRestartAttempts`）
  - **扩展字段**（`ProcessTask` 的 `SubTaskStart` `20001`、`SubTaskCompleted` `20002` 与 `ExceededLimit` `20003`）：
    - 新增 `details.full_task`：保留未经 `AbstractTask::callback` 剥离 `@` 前缀的原始完整节点名。
- **主仓消费**：`planner-runtime/src/core.rs`（`process_task_name`、`startup_milestone`、`is_game_disconnect`）、`planner-execution/src/evidence/reducer.rs`（登录开始判定与命名空间匹配）、`planner-execution/src/probe.rs`。

---

### 0003 — Windows `TemplResource` 扩展长路径支持

- **文件**：`0003-templ-resource-win-long-paths.patch`
- **分类 / 依赖**：`bugfix` / 无
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `TemplResource` 在 Windows 侧原生支持 `\\?\` 扩展长路径遍历目录与 `MAA_NS::imread`。
- **改动文件**：`src/MaaCore/Config/TemplResource.cpp`
- **补丁后契约**：
  - **平台隔离**：`to_extended_length_path()` 在 `#ifdef _WIN32` 下将绝对化、规范化后的路径转为 `\\?\<path>`（UNC 路径转为 `\\?\UNC\<server>\<share>`），避免突破 260 字符 `MAX_PATH` 导致模板加载失败；在 `#else`（Linux / macOS）下直接返回原路径。
  - 应用于 `TemplResource::load()` 的递归扫描根路径、子目录遍历，以及 `get_templ()` 的 `MAA_NS::imread()`。
- **主仓消费**：间接保护 `planner-runtime/src/core.rs`（`DynamicCore::load_resource`）加载官方热更新与 `custom-maa-planner/` 私有叠加资源（主仓 `planner-execution/src/resources.rs` 为兼容官方 Core 仍保留私有模板路径长度检查）。

---

### 0005 — 活动商店插件结构化结果、空黑名单与失败传播

- **文件**：`0005-event-shop-structured-result-and-error.patch`
- **分类 / 依赖**：`mixed`（`bugfix` + `protocol-extension`） / 无
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `EventShopTaskPlugin` 支持空/省略 `blacklist`、移除默认 20 次静默重试、发射 `EventShopResult` 并将插件错误传播为 `TaskChainError`。
- **改动文件**：`src/MaaCore/Task/Interface/CustomTask.cpp`、`src/MaaCore/Task/MiniGame/EventShopTaskPlugin.{h,cpp}`、`src/MaaCore/Task/ProcessTask.{h,cpp}`
- **补丁后契约**：
  - **Task 参数**（`Custom` 任务，`task_names` 含 `"SS@Store@Begin"`）：
    - `params.event_shop.blacklist`（`array<string>`，可选，默认 `[]`）：允许省略或为空数组（空黑名单时跳过商品名 OCR 直接点选最左侧可买商品）；非字符串元素仍使 `set_params` 返回 `false`。
  - **内部修复**：`CustomTask` 复用已有插件并将 `retry_times` 设为 `0`（避免外层静默重试 20 次）；区分实际成功兑换次数 `m_purchased_count` 与尝试次数 `attempts`（上限 `100`）；`ProcessTask` 新增 `mark_failed()` 与 `NodeStatus::PluginFailed`，插件失败不再吞成 `TaskChainCompleted` 而是发出 `TaskChainError`（`10000`）。
  - **新增回调**（`SubTaskExtraInfo` `20003`，`what = "EventShopResult"`；同时附加于 `EventShopTask` 的 `SubTaskCompleted` / `SubTaskError` `details`）：
    - `details.reason`：`"completed"` | `"unlimited_reached"` | `"underfunded"` | `"failed"`
    - `details.purchased_count`：`int`
    - `details.error`（仅 `reason == "failed"` 时存在）：`"max_purchase_exceeded"` | `"purchase_failed"` | `"swipe_failed"`
- **主仓消费**：能力门禁 `CoreCapabilities::structured_event_shop()`（`core_patch_required:event_shop_result`）；消费方位于 `planner-execution/src/shop.rs`、`planner-execution/src/evidence/reducer.rs`、`planner-planning/src/shop.rs`。

---

### 0006 — 战斗结构化回调、单次 `cur_times` 补全与一星/磨难识别

- **文件**：`0006-fight-structured-callbacks.patch`
- **分类 / 依赖**：`mixed`（`protocol-extension` + `upstream-feature`） / 无（被 `0008` 依赖）
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `FightTask` 发出 `FightStopped` / `UseStone` 回调、补全单次结算 `StageDrops.cur_times`，且 `StageDropsImageAnalyzer` 支持 1★ 合成模板识别并公开 `analyze_stars()` / `is_adverse()`。
- **改动文件**：`src/MaaCore/Task/Fight/{FightTimesTaskPlugin,MedicineCounterTaskPlugin,StageDropsTaskPlugin}.{h,cpp}`、`src/MaaCore/Task/Interface/FightTask.{h,cpp}`、`src/MaaCore/Vision/Miscellaneous/StageDropsImageAnalyzer.{h,cpp}`
- **补丁后契约**：
  - **新增回调 `FightStopped`**（`SubTaskExtraInfo` `20003`，单次 `FightTask` 至多发一次）：
    - `details.reason`：`"times_reached"` | `"insufficient_sanity"` | `"defeat"` | `"offline"` | `"stage_without_reward"` | `"drops_reached"` | `"annihilation_weekly_limit"` | `"exceeded_limit"`
    - `details.times_finished`：`int`
    - `details.current_sanity`（可选 `int`，`>= 0` 时存在）
    - `details.sanity_cost`（可选 `int`，`>= 0` 时存在）
  - **新增回调 `UseStone`**（`SubTaskExtraInfo` `20003`，每次 `*StoneConfirm` 完成后发射）：
    - `details.count`：`1`
    - `details.total_used`：`int`
    - `details.max_count`（可选 `int`，`>= 0` 时存在）
  - **扩展 `StageDrops` 回调**：当 `m_times == -1`（无 `×N` 徽章的单次结算）时在回调 JSON 中补填 `details.cur_times = 1`；当 `m_times == -2`（OCR 失败）时回退使用 `FightTimesTaskPlugin::get_series_current()`（仅写回调字段，不改 `m_times`，不影响企鹅物流/一图流上报）。
  - **识别增强**：`StageDropsImageAnalyzer` 公开 `analyze_stars()` 与 `is_adverse()`；当 2★/3★/磨难模板均未命中时，在内存中由 `StageDrops-Stars-2.png` 合成 1★ 模板完成识别。
- **主仓消费**：能力门禁 `CoreCapabilities::structured_fight_callbacks()`（`core_patch_required:use_stone`）；消费方位于 `planner-runtime/src/core.rs`（`offline` 掉线判定）、`planner-execution/src/farming.rs`（碎石额度扣减）与 `planner-execution/src/evidence/summarize.rs`。

---

### 0007 — 基建源石碎片配方原生选择与回调

- **文件**：`0007-infrast-originium-shard-recipe.patch`
- **分类 / 依赖**：`mixed`（`upstream-feature` + `protocol-extension`） / 无
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `Infrast` 原生支持 `originium_shard_recipe`（`Orirock` / `Device`）参数并输出 `OriginiumShardRecipeSelected` / `OriginiumShardRecipeFailed` 结构化回调。
- **改动文件**：`src/MaaCore/Common/AsstInfrastDef.h`、`src/MaaCore/Task/Infrast/{InfrastProductionTask,ReplenishOriginiumShardTaskPlugin}.{h,cpp}`、`src/MaaCore/Task/Interface/InfrastTask.cpp`
- **补丁后契约**：
  - **Task 参数**（`Infrast`）：
    - `originium_shard_recipe`（`string`，可选，默认 `""`）：不区分大小写接受 `""`（沿用上游默认行为）、`"Orirock"`（固源岩）、`"Device"`（装置）；非法值使 `set_params` 返回 `false`。指定非空配方时强制启用 `ReplenishOriginiumShardTaskPlugin`（内部自主重试）。
  - **新增回调**（`SubTaskExtraInfo` `20003`，继承 `details.facility` 与 `details.index`）：
    - `what = "OriginiumShardRecipeSelected"`：`details.recipe`（`"Orirock"` | `"Device"`）、`details.already_max`（`bool`）
    - `what = "OriginiumShardRecipeFailed"`：`details.recipe`（`"Orirock"` | `"Device"`）、`details.stage`（`"open_shard_tab"` | `"select_recipe"` | `"confirm_product_change"` | `"final_confirm"` | `"post_confirm"` | `"verify_product_changed"` | `"unknown"`）
- **主仓消费**：能力门禁 `CoreCapabilities::originium_shard_recipe()`（`core_patch_required:originium_shard_recipe`）；消费方位于 `planner-planning/src/daily/builder.rs`、`planner-execution/src/{runner,engine,evidence/summarize}.rs`。

---

### 0008 — 作业双信号漏怪弃战、自动重开与战斗结果回调

- **文件**：`0008-copilot-auto-restart-and-battle-result.patch`
- **分类 / 依赖**：`mixed`（`upstream-feature` + `protocol-extension`） / **依赖 `0006`**
- **上游追踪**：[MaaAssistantArknights/MaaAssistantArknights#17535](https://github.com/MaaAssistantArknights/MaaAssistantArknights/pull/17535)（状态：`open` — *feat: 自动战斗支持漏怪退出与多作业自动重开*）
- **删除条件**：上游合并 PR #17535（或等价 `auto_restart` / `auto_restart_times` 与 `CopilotAutoRestart` 协议）且原生支持 `wait_for_result` + 含星级与磨难字段的 `CopilotBattleResult` 回调。
- **改动文件**：`src/MaaCore/Task/{BattleHelper,Interface/CopilotTask,Miscellaneous/BattleProcessTask}.{h,cpp}`、`src/MaaCore/Task/Miscellaneous/BattleFormationTask.h`、`src/MaaCore/Vision/Battle/BattlefieldMatcher.{h,cpp}`
- **补丁后契约**：
  - **Task 参数**（`Copilot`）：
    - `auto_restart`（`bool`，默认 `false`）：开启漏怪检测与失败/漏怪自动重开循环（未开启且 `wait_for_result == false` 时退回上游原逻辑）。
    - `auto_restart_times`（`int`，默认 `3`，限幅 `1..=999`）：最大重开次数（总尝试 `1 + auto_restart_times`）。
    - `wait_for_result`（`bool`，默认 `false`）：单关作业也强制等待结算并输出 `CopilotBattleResult`。
  - **漏怪与重开机制**：`BattlefieldMatcher` + `BattleHelper` 双信号判漏（红心图标 `BattleHpFlag2` 立即触发，或锁定初始血量后 HP 归零 / 连续两次下降触发）；`BattleProcessTask` 取消干员选中并弃战（兼容 1 血关提前结算）；重开时若未借助战则跳过编队，借助战时调用 `BattleFormationTask::reset_formation_cache()` 重新编队。
  - **新增回调**（`SubTaskExtraInfo` `20003`）：
    - `what = "CopilotBattleResult"`：`details.stage_name`（`string`）、`details.outcome`（`"victory"` | `"defeat"` | `"abandoned_leak"` | `"sandbox"` | `"unknown"`）、`details.stars`（`0..=3`，依赖 `0006` 的 `analyze_stars()`）、`details.is_adverse`（`bool`，依赖 `0006` 的 `is_adverse()`）、`details.leaked`（`bool`）、`details.attempt`（1-based `int`）、`details.will_restart`（`bool`）。
    - `what = "CopilotAutoRestart"`：`details.state`（`"Enabled"` | `"Restarting"` | `"LimitReached"` | `"Recovered"`）、`details.times`、`details.max_times`、`details.reason`（`"None"` | `"EnemyLeak"` | `"MissionFailed"`）、`details.run_index`、`details.run_count`。
- **主仓消费**：能力门禁 `CoreCapabilities::copilot_auto_restart()`（`core_patch_required:copilot_auto_restart`）与 `copilot_battle_result()`（`core_patch_required:copilot_battle_result`）；消费方位于 `planner-execution/src/{clearance,evidence,evidence/reducer}.rs`；`sss.rs`/`driver.rs` 会显式剥离 `SSSCopilot` 的 `auto_restart` 以守住“保全不撤退重开”的业务不变量。

---

### 0009 — 保全派驻原生自动编队与队伍确认页衔接

- **文件**：`0009-sss-native-formation.patch`
- **分类 / 依赖**：`upstream-feature` / 无
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `SSSCopilot` 原生启用 `BattleFormationTask`，支持 `formation` / `formation_opers` / `ignore_requirements` 并支持从 `SSSTeamConfirm` 衔接开战。
- **改动文件**：`src/MaaCore/Task/Interface/SSSCopilotTask.cpp`、`src/MaaCore/Task/Miscellaneous/BattleFormationTask.cpp`
- **补丁后契约**：
  - **Task 参数**（`SSSCopilot`）：
    - `formation`（`bool`，默认 `false`）：启用原生 `BattleFormationTask`（原代码硬编码禁用）。
    - `ignore_requirements`（`bool`，默认 `true`）：透传给 `BattleFormationTask`。
    - `formation_opers`（可选 `array<object>`）：每项按 `CopilotConfig::parse_oper_usage` 解析（如 `{"name": "...", "skill": 3}`）并作为单干员分组传入 `set_assigned_groups`。
  - **内部行为**：`SSSCopilotTask` 的启动任务链加入 `SSSTeamConfirm`（允许外部先选好战术装备再直连开战）；`BattleFormationTask` 针对 `DataResource::SSSCopilot` 识别右上角 `"快捷编队"` 入口并附带 `"确认"` 按钮兜底（当前为简中客户端 OCR 字面量）。
- **主仓消费**：能力门禁 `CoreCapabilities::sss_formation()`（`core_patch_required:sss_formation`）；消费方位于 `planner-execution/src/sss.rs`。

---

### 0010 — 活动商店有限池清空后无限池自动清仓

- **文件**：`0010-event-shop-unlimited-item.patch`
- **分类 / 依赖**：`mixed`（`upstream-feature` + `protocol-extension`） / **依赖 `0005`**
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `EventShopTaskPlugin` 原生支持 `params.event_shop.unlimited_item` 并在结果中回报无限池兑换计数。
- **改动文件**：`src/MaaCore/Task/Interface/CustomTask.cpp`、`src/MaaCore/Task/MiniGame/EventShopTaskPlugin.{h,cpp}`
- **补丁后契约**：
  - **Task 参数**（`Custom` 任务，`task_names` 含 `"SS@Store@Begin"`）：
    - `params.event_shop.unlimited_item`（`string` 或 `null`，可选，默认 `""` 禁用）：有限池扫描触发 `UnlimitedReached` 或滑屏耗尽后，自动关闭弹窗、放宽横向 ROI 从右向左扫描商品、按等价类匹配目标商品名并校验 `SS@Store@CheckUnlimited` 无限标志，随后循环拉满兑换（上限 `MaxUnlimitedPurchases = 20`）直至代币不足或失败（尽力而为，不将已清空的有限池置为失败）。
  - **扩展回调字段**（`EventShopResult` / `EventShopTaskPlugin::basic_info()`）：
    - `details.unlimited_purchased_count`（`int`，当配置了 `unlimited_item` 或实际兑换次数 `> 0` 时存在）。
- **主仓消费**：复挂在 `CoreCapabilities::structured_event_shop()` 下；`planner-planning/src/shop.rs` 默认填入 `"unlimited_item": "龙门币"`，`planner-execution/src/shop.rs` 保留完整 `EventShopResult` 详情。

---

### 0011 — 切号登录复核目标账号与可见行中心点击

- **文件**：`0011-account-switch-verify-selected-account.patch`
- **分类 / 依赖**：`bugfix` / 无
- **上游追踪**：未提交（`unsubmitted`）
- **删除条件**：上游 `AccountSwitchTask` 修复下拉列表遮挡输入框导致的误判、将点击裁剪到列表可见区域中心、在点击登录前复核已选账号，且仅在未中断登录成功后发射 `AccountSwitch` 回调。
- **改动文件**：`src/MaaCore/Task/Miscellaneous/AccountSwitchTask.{h,cpp}`
- **补丁后契约**：
  - **行为修复**：
    - `check_account()` 单帧同时检测下拉列表是否展开（`AccountManagerTrashButton` / `AccountManagerTrashButtonBili`）与当前输入框账号是否匹配，仅当“列表已收起且输入框匹配”时才视作已选中目标账号。
    - `select_account(list_bottom)` 将目标行 ROI 裁剪至列表可见下边界内，拒绝宽高 `< 5 px` 的裁切结果，点击可见区域正中心防止边缘误触。
    - 选号后等待 500 ms 复核输入框（最多重试 `MaxSelectionAttempts = 3` 次）；未确认目标账号时严禁点击登录。
    - 仅在 `click_manager_login_button()` 成功且 `!need_exit()` 后才发射 `AccountSwitch` 回调（`details.account_name = m_account`）。
- **主仓消费**：`planner-daemon/src/production/prepare.rs` 与 `account.rs` 多账号切号流程直接受益，防止共享模拟器误登错误账号。

---

## 新增与维护补丁流程

1. 准备上游工作树并打上现有补丁：
   ```bash
   python scripts/build_core.py --prepare-only
   ```
2. 在 `work/maa/src/MaaCore/` 内修改代码并在 `work/maa` 中提交本地 commit（或保留工作区改动）。
3. 导出新补丁：
   ```bash
   python scripts/create_patch.py --name fix-something
   # 或从工作区未暂存改动导出：
   python scripts/create_patch.py --name fix-something --from-working-tree
   ```
4. 同步登记到 [`patches.toml`](patches.toml) 并在本手册补充总表行与 `### NNNN` 详细契约小节。
5. 运行校验并执行本地构建与冒烟测试：
   ```bash
   python scripts/validate_patches.py --check-readme
   python scripts/build_core.py
   python scripts/smoke_test_core.py --dist dist
   ```
6. 升级上游版本时：修改 `upstream-tag.txt`（及必要时的 `maaframework-tag.txt`），删除已被上游合入的补丁并同步更新 `patches.toml` 与本手册，再运行 `python scripts/build_core.py --clean-work` 验证。
