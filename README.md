# MaaCore-Patches

`MaaFullAuto/MaaCore-Patches` 是 `MaaCore.dll` 薄补丁集构建仓库：在不 fork 整个 `MaaAssistantArknights`（跳过 WPF GUI、更新器、大型测试集与 `resource/`）的前提下，仅针对 `src/MaaCore/` 维护少量补丁，产出独立可用的 `MaaCore.dll` 及运行库供 [MAA Full Auto](https://github.com/MaaFullAuto/MaaFullAuto) 自动加载与更新。

## 设计原则

- **Core 与 Resource 分离**：本仓库只负责编译 `MaaCore.dll`（及同目录原生运行库与 `MaaFramework` ControlUnit DLL）；`resource/` 完全交由 MAA Full Auto 走官方基础资源与热更新通道。
- **薄补丁集**：所有改动以 `patches/000N-*.patch` 形式保存，构建脚本默认强制限定在 `src/MaaCore/` 内。上游合入对应修复或特性后即可直接删除补丁。
- **零路径配置与一键回退**：MAA Full Auto 默认启用 `core_mode = "patched"`，会自动检查本仓库最新 GitHub Release 并校验更新；如需回退官方原版 Core，在 `config.toml` 或 WebUI 中切换为 `core_mode = "official"` 即可。

## 目录结构

- `upstream-tag.txt`：固定的上游 `MaaAssistantArknights` tag。
- `maaframework-tag.txt`：与上游对应的 `MaaXYZ/MaaFramework` ControlUnit 版本。
- `patches/`：按序号应用的 `src/MaaCore/` 补丁（清单与规范见 [`patches/README.md`](patches/README.md)）。
- `scripts/build-core.ps1`：Windows 本地构建脚本，负责浅克隆上游、应用补丁、拉取 `MaaDeps` 与 `MaaFramework` ControlUnits 并编译 `MaaCore.dll` 到 `dist/`。
- `scripts/create-patch.ps1`：从 `work/maa` 导出新的编号补丁到 `patches/`。
- `scripts/smoke-test-core.py`：对 `dist/MaaCore.dll` 做黑盒 `ctypes` 冒烟校验（验证导出符号、`AsstGetVersion()` 版本号含 `+patches.<rev>` 与 `dist/manifest.json` 的 SHA-256）。
- `.github/workflows/build-core.yml`：
  - `pull_request -> main`：运行编译与黑盒冒烟测试作为合入门禁（不发版）。
  - `push -> main`（或手动推送 `v*` tag）：构建、测试并自动递增修订号发布 GitHub Release（Tag 格式 `v<upstream>-patches.<rev>`，DLL 内部版本 `v<upstream>+patches.<rev>`，同一上游版本从 `1` 单调递增）。
- `.github/workflows/track-upstream.yml`：每日定时检查 `MaaAssistantArknights` 最新稳定版并试跑 `git am --3way`；补丁干净通过时自动提 PR 到 `dev` 更新 `upstream-tag.txt`，出现冲突时自动创建 Issue 附上冲突日志。

## 本地构建（Windows）

前置依赖：Git、CMake（>= 3.23）、Python 3、Visual Studio 2022 或 2026（含 C++ x64 工具集）。

```powershell
# 拉取上游 tag、初始化最小子模块、应用 patches/*.patch 并编译到 dist/
.\scripts\build-core.ps1
```

常用参数：
- `-PrepareOnly`：仅准备 `work/maa` 源码树并应用补丁，方便开发或调试补丁。
- `-CleanWork`：清空 `work/maa` 后重新浅克隆。
- `-PatchRevision <N>`：显式指定 `+patches.<N>` 修订号。
- `-Generator "Visual Studio 17 2022"`：显式指定 CMake Generator（默认通过 `vswhere.exe` 自动检测）。
- `-SkipMaaDeps` / `-SkipMaaFramework`：本地已有依赖缓存时跳过下载步骤。

构建完成后，`dist/` 内包含 `MaaCore.dll`、运行库、`*Win32ControlUnit*` / `*AdbControlUnit*` 以及记录版本、补丁清单与 SHA-256 的 `dist/manifest.json`。

## 维护补丁与升级上游

1. 准备源码树：`.\scripts\build-core.ps1 -PrepareOnly`
2. 在 `work/maa/src/MaaCore/` 中修改代码并提交（或保留工作区改动）。
3. 导出补丁：
   ```powershell
   # 从 work/maa 的最新 commit 导出
   .\scripts\create-patch.ps1 -Name my-core-fix

   # 或直接从 work/maa 未暂存工作区导出
   .\scripts\create-patch.ps1 -Name my-core-fix -FromWorkingTree
   ```
4. 上游发布新版后：更新 `upstream-tag.txt`（必要时同步 `maaframework-tag.txt`），删除已被上游合入的补丁，再运行 `.\scripts\build-core.ps1 -CleanWork` 验证。
