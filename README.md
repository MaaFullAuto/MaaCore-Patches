# MaaCore-Patches

`MaaFullAuto/MaaCore-Patches` 是 `MaaCore` 薄补丁集构建仓库：在不 fork 整个 `MaaAssistantArknights`（跳过 WPF GUI、更新器、大型测试集与 `resource/`）的前提下，仅针对 `src/MaaCore/` 维护少量补丁，产出独立可用的原生 `MaaCore` 共享库（Windows `MaaCore.dll`，并预留 Linux `libMaaCore.so` / macOS `libMaaCore.dylib` 跨平台扩展架构）供 [MAA Full Auto](https://github.com/MaaFullAuto/MaaFullAuto) 自动下载、校验与加载。

## 设计原则

- **Core 与 Resource 分离**：本仓库只编译 `MaaCore` 共享库及其同目录原生运行库与 `MaaFramework` ControlUnit；`resource/` 完全交由 MAA Full Auto 走官方基础资源与热更新通道。
- **薄补丁集 + 单一事实源**：所有改动以 `patches/000N-*.patch` 形式限定在 `src/MaaCore/` 内，并与 [`patches/patches.toml`](patches/patches.toml)（结构化元数据、依赖、上游 PR 追踪、删除条件）及 [`patches/README.md`](patches/README.md)（逐补丁详细行为契约）强校验一致。上游合入对应修复或特性后即可直接删除补丁。
- **零路径配置与 GitHub 原生校验**：MAA Full Auto 默认启用 `core_mode = "patched"`，自动跟踪本仓库最新 GitHub Release 并校验 GitHub 原生资产 SHA-256 `digest`（不再附带多余的 `SHA256SUMS.txt`）；如需回退官方原版 Core，在配置或 WebUI 中切换为 `core_mode = "official"` 即可。
- **跨平台可扩展**：C++ 补丁层仅 `0003` 含平台差异且已做 `#ifdef _WIN32` 隔离；构建、导出、校验与冒烟脚本已全部统一为无第三方依赖的跨平台 Python（3.11+），目标映射与主仓 `PlatformTarget` 保持一致（`win-x64`、`linux-x64`、`macos-arm64`、`macos-x64`）。当前 CI 仅激活 `win-x64`，未来接入非 Windows 平台时只需在 matrix 中启用对应项。

## 目录结构

- `upstream-tag.txt`：固定的上游 `MaaAssistantArknights` tag。
- `maaframework-tag.txt`：与上游对应的 `MaaXYZ/MaaFramework` ControlUnit 版本。
- `patches/`：
  - `000N-*.patch`：按序号应用的 `src/MaaCore/` 补丁。
  - [`patches/patches.toml`](patches/patches.toml)：补丁元数据与上游 PR 追踪清单（唯一事实源）。
  - [`patches/README.md`](patches/README.md)：补丁规则、总表与逐补丁完整行为/参数/回调契约。
- `scripts/`（Python 3.11+ 标准库，无第三方依赖）：
  - `targets.py`：跨平台目标规格表（`win-x64` / `linux-x64` / `macos-arm64` / `macos-x64`），对齐主仓产物命名。
  - `validate_patches.py`：强校验 `patches.toml`、`.patch` 路径边界、依赖顺序、`patches/README.md` 覆盖度，并支持 `--check-upstream-prs` 查询上游 PR 合入状态。
  - `build_core.py`：跨平台构建与打包脚本，负责浅克隆上游、应用补丁、拉取 `MaaDeps` 与 `MaaFramework` ControlUnit、编译 `MaaCore` 到 `dist/` 并生成 `dist/manifest.json` 与发布归档。
  - `create_patch.py`：从 `work/maa` 导出新的编号补丁到 `patches/`。
  - `smoke_test_core.py`：跨平台黑盒 `ctypes` 冒烟测试（核验 `dist/manifest.json` 哈希、导出符号与 `AsstGetVersion()` 中的 `+patches.<rev>`）。
- `.github/workflows/build-core.yml`：
  - `detect-changes` + `check-patches`：所有 PR 与推送均强制运行 `validate_patches.py --check-readme`；涉及补丁或脚本变更时在 Ubuntu 上实测 `git am --3way` 试打全部补丁（约 15 秒通过 `CI Gate`，避免 PR 与合入 `main` 重复编译两次；若需在 PR 阶段预编译，给 PR 加上 `ci-build` 标签即可触发）。
  - `resolve` → `build`（多平台 matrix，当前启用 `win-x64`）→ `release`（合入 `main`、推送 `v*` tag 或手动开启 `publish_release` 时单次编译、冒烟测试并发布 GitHub Release，Tag 格式 `v<upstream>-patches.<rev>`，产物遵循统一命名 `MaaCore-<tag>-<platform>.<ext>`，如 `MaaCore-v6.23.5-patches.3-win-x64.zip`）→ `ci-gate`。
- `.github/workflows/track-upstream.yml`：每日定时检查 `MaaAssistantArknights` 最新稳定版、自动检测 `patches.toml` 中追踪的上游 PR 是否已合入，并试跑 `git am --3way`；干净通过时自动向 `main` 提 PR 更新 `upstream-tag.txt`，冲突时创建 Issue 附上日志与可删补丁提醒。

## 本地构建与校验

前置依赖：Git、Python >= 3.11、CMake >= 3.23；Windows 需 Visual Studio 2022 或 2026（含 C++ x64 工具集），Linux/macOS 需 Ninja（或 Make）及对应 C++20 工具链。

```bash
# 校验补丁清单、路径范围与文档一致性
python scripts/validate_patches.py --check-readme

# 自动识别当前宿主平台，拉取上游、打补丁并编译到 dist/
python scripts/build_core.py

# 运行黑盒冒烟测试
python scripts/smoke_test_core.py --dist dist
```

常用参数：
- `--target <win-x64|linux-x64|macos-arm64|macos-x64>`：显式指定构建目标（默认自动检测宿主）。
- `--prepare-only`：仅准备 `work/maa` 源码树并应用补丁，便于开发或调试补丁。
- `--clean-work`：清空 `work/maa` 后重新浅克隆。
- `--patch-revision <N>`：显式指定 `+patches.<N>` 修订号。
- `--package <path>`：构建完成后打包为发布压缩包（Windows `.zip` / Unix `.tar.gz`）。
- `--skip-maadeps` / `--skip-maaframework`：本地已有依赖缓存时跳过下载步骤。

构建完成后，`dist/` 内包含对应平台的 `MaaCore` 动态库、运行库、ControlUnit 以及记录目标平台、版本、补丁清单与 SHA-256 的 `dist/manifest.json`。

## 维护补丁与升级上游

详见 [`patches/README.md`](patches/README.md#新增与维护补丁流程) 与 [`AGENTS.md`](AGENTS.md)。
