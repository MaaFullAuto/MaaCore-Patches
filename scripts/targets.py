#!/usr/bin/env python3
"""Target platform metadata shared across MaaCore-Patches scripts.

Archive names and core library filenames are aligned with
`MaaFullAuto`'s `crates/planner-runtime/src/platform.rs`.
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class TargetSpec:
    name: str
    os_family: str  # "windows" | "linux" | "macos"
    maadeps_triplet: str
    cmake_triplet: str
    maaframework_asset_glob: str
    control_unit_globs: tuple[str, ...]
    core_library: str
    archive_name: str
    archive_format: str  # "zip" | "tar.gz"
    with_emulator_extras: bool
    cmake_toolchain: str | None = None
    osx_arch: str | None = None


TARGETS: dict[str, TargetSpec] = {
    "win-x64": TargetSpec(
        name="win-x64",
        os_family="windows",
        maadeps_triplet="x64-windows",
        cmake_triplet="maa-x64-windows",
        maaframework_asset_glob="*win-x86_64*.zip",
        control_unit_globs=("*Win32ControlUnit*", "*AdbControlUnit*"),
        core_library="MaaCore.dll",
        archive_name="MaaCore-custom-win-x64.zip",
        archive_format="zip",
        with_emulator_extras=True,
    ),
    "linux-x64": TargetSpec(
        name="linux-x64",
        os_family="linux",
        maadeps_triplet="x64-linux",
        cmake_triplet="maa-x64-linux",
        maaframework_asset_glob="*linux-x86_64*.zip",
        control_unit_globs=("*AdbControlUnit*",),
        core_library="libMaaCore.so",
        archive_name="MaaCore-custom-linux-x64.tar.gz",
        archive_format="tar.gz",
        with_emulator_extras=False,
        cmake_toolchain="src/MaaUtils/MaaDeps/cmake/maa-x64-linux-toolchain.cmake",
    ),
    "macos-arm64": TargetSpec(
        name="macos-arm64",
        os_family="macos",
        maadeps_triplet="arm64-osx",
        cmake_triplet="maa-arm64-osx",
        maaframework_asset_glob="*macos-aarch64*.zip",
        control_unit_globs=("*AdbControlUnit*",),
        core_library="libMaaCore.dylib",
        archive_name="MaaCore-custom-macos-arm64.tar.gz",
        archive_format="tar.gz",
        with_emulator_extras=False,
        osx_arch="arm64",
    ),
    "macos-x64": TargetSpec(
        name="macos-x64",
        os_family="macos",
        maadeps_triplet="x64-osx",
        cmake_triplet="maa-x64-osx",
        maaframework_asset_glob="*macos-x86_64*.zip",
        control_unit_globs=("*AdbControlUnit*",),
        core_library="libMaaCore.dylib",
        archive_name="MaaCore-custom-macos-x64.tar.gz",
        archive_format="tar.gz",
        with_emulator_extras=False,
        osx_arch="x86_64",
    ),
}


def detect_host_target() -> str:
    machine = platform.machine().lower()
    is_arm64 = machine in ("arm64", "aarch64")
    is_x64 = machine in ("amd64", "x86_64", "x64")

    if sys.platform == "win32" and is_x64:
        return "win-x64"
    if sys.platform.startswith("linux") and is_x64:
        return "linux-x64"
    if sys.platform == "darwin":
        if is_arm64:
            return "macos-arm64"
        if is_x64:
            return "macos-x64"
    raise ValueError(
        f"Unsupported host platform ({sys.platform}/{machine}); pass --target explicitly from {sorted(TARGETS)}"
    )


def get_target(name: str | None) -> TargetSpec:
    resolved = name or detect_host_target()
    if resolved not in TARGETS:
        raise ValueError(f"Unknown target '{resolved}'; expected one of {sorted(TARGETS)}")
    return TARGETS[resolved]
