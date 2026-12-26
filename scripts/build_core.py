#!/usr/bin/env python3
"""Cross-platform builder for patched MaaCore shared libraries.

Supports `win-x64`, `linux-x64`, `macos-arm64`, and `macos-x64` via `scripts/targets.py`.
Uses Python standard library only (Python 3.11+).
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

from targets import TARGETS, TargetSpec, get_target
from validate_patches import validate_patches

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_UPSTREAM_REPO = "https://github.com/MaaAssistantArknights/MaaAssistantArknights.git"
PORTABLE_CMAKE_VERSION = "3.31.6"
PORTABLE_CMAKE_SHA256 = "d163cd3ab4959b0a53fa8988f2ddbd2e6c501658201e6a154386bad9dbe4f836"


def run_checked(cmd: list[str], cwd: Path | None = None) -> None:
    print(f">> {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=cwd)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed with exit code {proc.returncode}: {' '.join(cmd)}")


def capture_checked(cmd: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed with exit code {proc.returncode}: {' '.join(cmd)}\n{proc.stderr}"
        )
    return proc.stdout.strip()


def read_pinned_tag(explicit: str | None, filename: str) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    path = REPO_ROOT / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing pinned version file: {path}")
    value = path.read_text(encoding="utf-8-sig").strip()
    if not value:
        raise ValueError(f"Pinned version file is empty: {path}")
    return value


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def github_headers() -> dict[str, str]:
    headers = {
        "User-Agent": "maa-core-patches-builder",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def download_file(url: str, dest: Path, headers: dict[str, str] | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "maa-core-patches-builder"})
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1024 * 1024)
    tmp.replace(dest)


def find_vswhere() -> Path | None:
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft Visual Studio/Installer/vswhere.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Microsoft Visual Studio/Installer/vswhere.exe",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def resolve_cmake(cache_root: Path, target: TargetSpec) -> str:
    found = shutil.which("cmake")
    if found:
        return found

    if target.os_family == "windows":
        vswhere = find_vswhere()
        if vswhere:
            proc = subprocess.run(
                [
                    str(vswhere),
                    "-all",
                    "-prerelease",
                    "-products",
                    "*",
                    "-requires",
                    "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                    "-property",
                    "installationPath",
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    bundled = (
                        Path(line.strip())
                        / "Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe"
                    )
                    if bundled.is_file():
                        return str(bundled)

        cmake_cache = cache_root / f"cmake-{PORTABLE_CMAKE_VERSION}"
        cmake_exe = cmake_cache / f"cmake-{PORTABLE_CMAKE_VERSION}-windows-x86_64/bin/cmake.exe"
        if cmake_exe.is_file():
            return str(cmake_exe)
        zip_path = cmake_cache / f"cmake-{PORTABLE_CMAKE_VERSION}-windows-x86_64.zip"
        if not zip_path.is_file():
            url = (
                f"https://github.com/Kitware/CMake/releases/download/"
                f"v{PORTABLE_CMAKE_VERSION}/cmake-{PORTABLE_CMAKE_VERSION}-windows-x86_64.zip"
            )
            print(f"CMake not found in PATH; downloading portable CMake {PORTABLE_CMAKE_VERSION} -> {zip_path}")
            download_file(url, zip_path)
        actual_sha = sha256_file(zip_path)
        if actual_sha != PORTABLE_CMAKE_SHA256:
            zip_path.unlink(missing_ok=True)
            raise RuntimeError(
                f"Portable CMake SHA-256 mismatch: expected {PORTABLE_CMAKE_SHA256}, got {actual_sha}"
            )
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(cmake_cache)
        if not cmake_exe.is_file():
            raise RuntimeError(f"Extracted portable CMake missing executable: {cmake_exe}")
        return str(cmake_exe)

    raise RuntimeError("cmake executable not found in PATH")


def resolve_generator(explicit: str | None, target: TargetSpec) -> str:
    if explicit and explicit.strip():
        return explicit.strip()

    if target.os_family == "windows":
        vswhere = find_vswhere()
        if vswhere:
            for prop in ("catalog_productLineVersion", "installationVersion"):
                proc = subprocess.run(
                    [
                        str(vswhere),
                        "-all",
                        "-prerelease",
                        "-products",
                        "*",
                        "-requires",
                        "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                        "-property",
                        prop,
                    ],
                    capture_output=True,
                    text=True,
                )
                if proc.returncode != 0:
                    continue
                values = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
                if any(v in ("18", "2026") or v.startswith("18.") for v in values):
                    return "Visual Studio 18 2026"
                if any(v in ("17", "2022") or v.startswith("17.") for v in values):
                    return "Visual Studio 17 2022"
        raise RuntimeError(
            "No Visual Studio 2022/2026 C++ x64 toolset found via vswhere.exe. Pass --generator explicitly."
        )

    if shutil.which("ninja"):
        return "Ninja Multi-Config"
    return "Unix Makefiles"


def install_maaframework_control_units(
    tag: str,
    target: TargetSpec,
    cache_root: Path,
    dist_dir: Path,
) -> list[str]:
    fw_cache = cache_root / f"maaframework-{tag}-{target.name}"
    extract_dir = fw_cache / "extracted"
    fw_cache.mkdir(parents=True, exist_ok=True)

    cached_zips = [p for p in fw_cache.iterdir() if p.is_file() and fnmatch.fnmatch(p.name, target.maaframework_asset_glob)]
    if cached_zips:
        zip_path = cached_zips[0]
        print(f"Using cached MaaFramework archive: {zip_path}")
    else:
        release_url = f"https://api.github.com/repos/MaaXYZ/MaaFramework/releases/tags/{tag}"
        print(f"Fetching MaaFramework release metadata: {release_url}")
        req = urllib.request.Request(release_url, headers=github_headers())
        with urllib.request.urlopen(req, timeout=30) as resp:
            release = json.loads(resp.read().decode("utf-8"))
        matched = [
            asset
            for asset in release.get("assets", [])
            if fnmatch.fnmatch(asset.get("name", ""), target.maaframework_asset_glob)
        ]
        if not matched:
            raise RuntimeError(
                f"No asset matching '{target.maaframework_asset_glob}' in MaaXYZ/MaaFramework release {tag}"
            )
        asset = matched[0]
        zip_path = fw_cache / asset["name"]
        print(f"Downloading {asset['browser_download_url']} -> {zip_path}")
        download_file(asset["browser_download_url"], zip_path, headers=github_headers())

    if not ((extract_dir / "bin").is_dir() or (extract_dir / "lib").is_dir()):
        if extract_dir.exists():
            shutil.rmtree(extract_dir)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(extract_dir)

    search_dirs = [d for d in (extract_dir / "bin", extract_dir / "lib") if d.is_dir()]
    copied: list[str] = []
    for pattern in target.control_unit_globs:
        matches: list[Path] = []
        for directory in search_dirs:
            for item in sorted(directory.iterdir()):
                if item.is_file() and fnmatch.fnmatch(item.name, pattern):
                    matches.append(item)
        if not matches:
            raise RuntimeError(
                f"Expected MaaFramework binaries matching '{pattern}' under {[str(d) for d in search_dirs]}"
            )
        for src in matches:
            dst = dist_dir / src.name
            shutil.copy2(src, dst)
            if src.name not in copied:
                copied.append(src.name)
    return copied


def package_dist(dist_dir: Path, archive_path: Path, archive_format: str) -> Path:
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in dist_dir.rglob("*") if p.is_file())
    if not files:
        raise RuntimeError(f"Dist directory is empty: {dist_dir}")

    if archive_format == "zip":
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for item in files:
                arcname = item.relative_to(dist_dir).as_posix()
                zf.write(item, arcname=arcname)
    elif archive_format == "tar.gz":
        with tarfile.open(archive_path, "w:gz") as tf:
            for item in files:
                arcname = item.relative_to(dist_dir).as_posix()
                tf.add(item, arcname=arcname)
    else:
        raise ValueError(f"Unsupported archive format: {archive_format}")
    return archive_path


def prepare_upstream_worktree(
    maa_source_dir: Path,
    upstream_repo: str,
    upstream_tag: str,
    target: TargetSpec,
    clean_work: bool,
) -> None:
    if clean_work and maa_source_dir.exists():
        print(f"Cleaning existing worktree: {maa_source_dir}")
        shutil.rmtree(maa_source_dir)

    if not (maa_source_dir / ".git").exists():
        run_checked(
            [
                "git",
                "-c",
                "core.autocrlf=false",
                "clone",
                "--depth",
                "1",
                "--branch",
                upstream_tag,
                upstream_repo,
                str(maa_source_dir),
            ]
        )
    else:
        if (maa_source_dir / ".git/rebase-apply").exists():
            subprocess.run(["git", "-C", str(maa_source_dir), "am", "--abort"], capture_output=True)
        run_checked(["git", "fetch", "--depth", "1", "origin", "tag", upstream_tag], cwd=maa_source_dir)
        run_checked(["git", "checkout", "--force", f"refs/tags/{upstream_tag}"], cwd=maa_source_dir)
        run_checked(["git", "reset", "--hard", "HEAD"], cwd=maa_source_dir)
        run_checked(["git", "clean", "-fd", "-e", "build"], cwd=maa_source_dir)

    submodules = ["src/MaaUtils"]
    if target.with_emulator_extras:
        submodules.append("3rdparty/EmulatorExtras")
    run_checked(["git", "submodule", "update", "--init", "--depth", "1", *submodules], cwd=maa_source_dir)


def apply_patches(
    maa_source_dir: Path,
    patches_dir: Path,
    *,
    allow_non_core_paths: bool,
) -> list[str]:
    entries = validate_patches(patches_dir, allow_non_core_paths=allow_non_core_paths)
    applied: list[str] = []
    for entry in entries:
        patch_path = patches_dir / entry["file"]
        first_line = patch_path.read_text(encoding="utf-8", errors="replace").splitlines()[0]
        if first_line.startswith("From "):
            run_checked(
                [
                    "git",
                    "-c",
                    "user.name=maa-core-patches",
                    "-c",
                    "user.email=patches@local",
                    "-c",
                    "commit.gpgsign=false",
                    "am",
                    "--3way",
                    str(patch_path),
                ],
                cwd=maa_source_dir,
            )
        else:
            run_checked(["git", "apply", "--3way", "--index", str(patch_path)], cwd=maa_source_dir)
            run_checked(
                [
                    "git",
                    "-c",
                    "user.name=maa-core-patches",
                    "-c",
                    "user.email=patches@local",
                    "-c",
                    "commit.gpgsign=false",
                    "commit",
                    "-m",
                    f"patch: {patch_path.name}",
                ],
                cwd=maa_source_dir,
            )
        applied.append(patch_path.name)
    return applied


def main() -> int:
    parser = argparse.ArgumentParser(description="Build patched MaaCore shared library")
    parser.add_argument("--target", choices=sorted(TARGETS), default=None, help="Target platform (defaults to host)")
    parser.add_argument("--upstream-tag", default=None)
    parser.add_argument("--maaframework-tag", default=None)
    parser.add_argument("--patch-revision", type=int, default=0)
    parser.add_argument("--upstream-repo", default=DEFAULT_UPSTREAM_REPO)
    parser.add_argument("--generator", default=None)
    parser.add_argument("--configuration", choices=("RelWithDebInfo", "Release", "Debug"), default="RelWithDebInfo")
    parser.add_argument("--work-dir", type=Path, default=REPO_ROOT / "work")
    parser.add_argument("--dist-dir", type=Path, default=REPO_ROOT / "dist")
    parser.add_argument("--cache-dir", type=Path, default=REPO_ROOT / ".cache")
    parser.add_argument("--package", type=Path, default=None, help="Optional output archive path (or directory)")
    parser.add_argument("--clean-work", action="store_true")
    parser.add_argument("--skip-patches", action="store_true")
    parser.add_argument("--allow-non-core-paths", action="store_true")
    parser.add_argument("--skip-maadeps", action="store_true")
    parser.add_argument("--skip-maaframework", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()

    target = get_target(args.target)
    upstream_tag = read_pinned_tag(args.upstream_tag, "upstream-tag.txt")
    framework_tag = read_pinned_tag(args.maaframework_tag, "maaframework-tag.txt")

    work_dir = args.work_dir.resolve()
    dist_dir = args.dist_dir.resolve()
    cache_dir = args.cache_dir.resolve()
    maa_source_dir = work_dir / "maa"
    build_dir = maa_source_dir / "build"
    patches_dir = REPO_ROOT / "patches"

    work_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    prepare_upstream_worktree(maa_source_dir, args.upstream_repo, upstream_tag, target, args.clean_work)

    applied_patches: list[str] = []
    if not args.skip_patches and patches_dir.is_dir():
        applied_patches = apply_patches(
            maa_source_dir,
            patches_dir,
            allow_non_core_paths=args.allow_non_core_paths,
        )

    if args.prepare_only:
        print(
            f"Prepared worktree at {maa_source_dir} "
            f"(target={target.name}, upstream={upstream_tag}, patches={len(applied_patches)})."
        )
        return 0

    if not args.skip_maadeps:
        run_checked(
            [sys.executable, "tools/maadeps-download.py", target.maadeps_triplet, "--cache-asset"],
            cwd=maa_source_dir,
        )

    cmake_exe = resolve_cmake(cache_dir, target)
    generator = resolve_generator(args.generator, target)
    effective_revision = args.patch_revision if args.patch_revision > 0 else len(applied_patches)
    version_label = f"{upstream_tag}+patches.{effective_revision}" if effective_revision > 0 else upstream_tag

    cmake_args = [
        cmake_exe,
        "-S",
        str(maa_source_dir),
        "-B",
        str(build_dir),
        "-G",
        generator,
        f"-DMAADEPS_TRIPLET={target.cmake_triplet}",
        "-DBUILD_WPF_GUI=OFF",
        "-DBUILD_DEBUG_DEMO=OFF",
        "-DBUILD_RESOURCE_UPDATER=OFF",
        "-DINSTALL_RESOURCE=OFF",
        "-DINSTALL_PYTHON=OFF",
        "-DINSTALL_FLATTEN=ON",
        f"-DWITH_EMULATOR_EXTRAS={'ON' if target.with_emulator_extras else 'OFF'}",
        f"-DMAA_HASH_VERSION={version_label}",
    ]
    if target.os_family == "windows" and generator.startswith("Visual Studio"):
        cmake_args.extend(["-A", "x64"])
    if target.cmake_toolchain:
        cmake_args.append(f"-DCMAKE_TOOLCHAIN_FILE={maa_source_dir / target.cmake_toolchain}")
    if target.osx_arch:
        cmake_args.append(f"-DCMAKE_OSX_ARCHITECTURES={target.osx_arch}")
    if generator == "Unix Makefiles":
        cmake_args.append(f"-DCMAKE_BUILD_TYPE={args.configuration}")

    print(f"Configuring MaaCore for {target.name} (generator='{generator}', version='{version_label}')")
    run_checked(cmake_args, cwd=maa_source_dir)

    jobs = str(os.cpu_count() or 4)
    build_cmd = [
        cmake_exe,
        "--build",
        str(build_dir),
        "--target",
        "MaaCore",
        "--parallel",
        jobs,
    ]
    if generator != "Unix Makefiles":
        build_cmd.extend(["--config", args.configuration])
    run_checked(build_cmd, cwd=maa_source_dir)

    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)

    install_cmd = [cmake_exe, "--install", str(build_dir), "--prefix", str(dist_dir)]
    if generator != "Unix Makefiles":
        install_cmd.extend(["--config", args.configuration])
    run_checked(install_cmd, cwd=maa_source_dir)

    for pattern in ("*.h", "*.pdb"):
        for item in dist_dir.glob(pattern):
            if item.is_file():
                item.unlink()
    for unwanted_dir in ("msvc-debug", "include"):
        target_dir = dist_dir / unwanted_dir
        if target_dir.is_dir():
            shutil.rmtree(target_dir)

    control_units: list[str] = []
    if not args.skip_maaframework:
        control_units = install_maaframework_control_units(framework_tag, target, cache_dir, dist_dir)

    core_path = dist_dir / target.core_library
    if not core_path.is_file():
        raise FileNotFoundError(f"Expected build output missing: {core_path}")

    core_hash = sha256_file(core_path)
    upstream_commit = capture_checked(["git", "rev-parse", f"refs/tags/{upstream_tag}"], cwd=maa_source_dir)
    try:
        patches_repo_sha = capture_checked(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT)
    except RuntimeError:
        patches_repo_sha = ""

    manifest = {
        "target": target.name,
        "upstream_tag": upstream_tag,
        "upstream_commit": upstream_commit,
        "maaframework_tag": framework_tag,
        "patch_revision": effective_revision,
        "patch_count": len(applied_patches),
        "patches_repo_sha": patches_repo_sha,
        "version_label": version_label,
        "configuration": args.configuration,
        "generator": generator,
        "applied_patches": applied_patches,
        "control_units": control_units,
        "core_library": target.core_library,
        "core_sha256": core_hash,
        "built_at_utc": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    manifest_path = dist_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("Build complete:")
    print(f"  Target   : {target.name}")
    print(f"  Library  : {core_path}")
    print(f"  SHA-256  : {core_hash}")
    print(f"  Manifest : {manifest_path}")

    if args.package is not None:
        release_tag = (
            f"{upstream_tag}-patches.{effective_revision}" if effective_revision > 0 else upstream_tag
        )
        out_path = args.package
        if out_path.is_dir() or str(args.package).endswith(("/", "\\")):
            out_path = out_path / target.archive_name(release_tag)
        archive = package_dist(dist_dir, out_path.resolve(), target.archive_format)
        print(f"  Archive  : {archive} (sha256={sha256_file(archive)})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
