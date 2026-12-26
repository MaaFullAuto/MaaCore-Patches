# MaaCore-Patches — Agent Instructions

## 仓库边界与架构不变量

1. **严格限定 `src/MaaCore/`**：
   - 所有补丁文件 `patches/000N-*.patch` 仅允许修改上游 `MaaAssistantArknights` 的 `src/MaaCore/` 目录。
   - **绝不修改 `resource/`**、WPF GUI、更新器或安装器。
2. **三者同步（唯一事实源）**：
   - 任何增删改补丁操作都必须同步更新三处：
     1. `patches/000N-<slug>.patch`
     2. `patches/patches.toml`（含 `depends_on`、`upstream_prs`、`upstream_status`、`drop_when`、`core_capabilities`）
     3. `patches/README.md`（总表 + `### 000N` 详细契约小节：改动文件、Task 参数、Callback 字段、主仓消费与删除条件）
   - 若补丁新增或改变了主仓消费的参数/回调契约，同步检查主仓 `MaaFullAuto` 的 `crates/planner-runtime/src/core.rs`（`CoreCapabilities`）与 `docs/dev/`。
3. **跨平台代码与脚本规范**：
   - C++ 补丁中涉及 OS 特定 API（如 Windows 路径/API）必须使用 `#ifdef _WIN32` 隔离并在 `#else` 保持标准 C++ 可编译。
   - 构建、导出、校验与冒烟脚本统一使用 Python 3.11+ 标准库（`scripts/*.py`），Release 归档遵循统一公式 `MaaCore-<tag>-<platform>.<ext>`（与主仓 `crates/planner-runtime/src/platform.rs` 严格一致）。
   - Release 资产依赖 GitHub 原生 SHA-256 `digest`，不再生成或上传 `SHA256SUMS.txt`。
4. **上游合入即删**：
   - 跟踪到某补丁对应的上游 PR 已合并且进入目标 `upstream-tag.txt` 后，直接删除该补丁及其元数据与文档段落，不留死补丁。

## 验证与 Git 协作规范

- **分支保护**：`main` 受分支保护并强制要求 `CI Gate` 通过（含管理员），禁止直接推送或提交到 `main`。从 `origin/main` 拉分支开发，通过 PR 合入 `main`。
- **本地验证**：
  - 每次改动至少运行 `python3 scripts/validate_patches.py --check-readme`（WSL 与 Windows 均可）。
  - 改动补丁、构建脚本或依赖版本时，在 Windows 侧通过 `powershell.exe`（不带 `-NoProfile`、重定向 `< /dev/null`）运行：
    ```powershell
    python scripts/build_core.py --target win-x64
    python scripts/smoke_test_core.py --dist dist --target win-x64
    ```
  - 发版由合入 `main` 后的 `.github/workflows/build-core.yml` 自动完成（同一上游版本自动递增 `+patches.<rev>`）。
