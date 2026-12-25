#!/usr/bin/env python3
"""Cross-platform black-box smoke test for a built custom MaaCore distribution."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import sys
from pathlib import Path

from targets import TARGETS, get_target

REQUIRED_EXPORTS = (
    "AsstGetVersion",
    "AsstSetUserDir",
    "AsstLoadResource",
    "AsstCreateEx",
    "AsstDestroy",
    "AsstAppendTask",
    "AsstStart",
    "AsstStop",
    "AsstRunning",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test built MaaCore library")
    parser.add_argument("--dist", type=Path, default=Path("dist"), help="Path to dist directory")
    parser.add_argument("--target", choices=sorted(TARGETS), default=None, help="Target platform")
    parser.add_argument(
        "--patches-dir",
        type=Path,
        default=Path("patches"),
        help="Path to patches directory used to count expected patches",
    )
    parser.add_argument(
        "--expected-upstream",
        type=str,
        default=None,
        help="Expected upstream tag (e.g. v6.23.5); defaults to upstream-tag.txt if present",
    )
    parser.add_argument(
        "--expected-revision",
        type=int,
        default=None,
        help="Expected +patches.<rev> revision number; defaults to manifest.json patch_revision or patch count",
    )
    args = parser.parse_args()

    dist_dir = args.dist.resolve()
    manifest_path = dist_dir / "manifest.json"
    manifest: dict | None = None
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))

    target_name = args.target or (manifest.get("target") if isinstance(manifest, dict) else None)
    target = get_target(target_name)
    lib_name = (manifest.get("core_library") if isinstance(manifest, dict) else None) or target.core_library
    lib_path = dist_dir / lib_name
    if not lib_path.is_file():
        print(f"ERROR: Core library not found at {lib_path}", file=sys.stderr)
        return 1

    expected_upstream = args.expected_upstream
    if expected_upstream is None:
        tag_file = Path("upstream-tag.txt")
        if tag_file.is_file():
            expected_upstream = tag_file.read_text(encoding="utf-8-sig").strip()

    patch_count = len(sorted(args.patches_dir.glob("[0-9][0-9][0-9][0-9]-*.patch")))
    if patch_count == 0:
        print(f"ERROR: No numbered patches found in {args.patches_dir}", file=sys.stderr)
        return 1

    manifest_revision = None
    if isinstance(manifest, dict):
        if isinstance(manifest.get("patch_revision"), int) and manifest["patch_revision"] > 0:
            manifest_revision = manifest["patch_revision"]
        actual_sha = sha256_file(lib_path)
        manifest_sha = str(manifest.get("core_sha256", "")).lower()
        if manifest_sha and manifest_sha != actual_sha:
            print(
                f"ERROR: manifest.json core_sha256 mismatch: {manifest_sha} != {actual_sha}",
                file=sys.stderr,
            )
            return 1
        print(f"OK: manifest.json core_sha256 verified ({actual_sha[:16]}...)")

    if os.name == "nt":
        os.add_dll_directory(str(dist_dir))
    lib = ctypes.CDLL(str(lib_path))

    missing = [sym for sym in REQUIRED_EXPORTS if not hasattr(lib, sym)]
    if missing:
        print(f"ERROR: Missing required exports: {missing}", file=sys.stderr)
        return 1

    lib.AsstGetVersion.restype = ctypes.c_char_p
    version_raw = lib.AsstGetVersion()
    if not version_raw:
        print("ERROR: AsstGetVersion() returned null/empty", file=sys.stderr)
        return 1
    version = version_raw.decode("utf-8", errors="replace")
    print(f"OK: AsstGetVersion() = {version}")

    expected_revision = (
        args.expected_revision
        if args.expected_revision is not None
        else (manifest_revision if manifest_revision is not None else patch_count)
    )
    expected_suffix = f"+patches.{expected_revision}"
    if expected_suffix not in version:
        print(
            f"ERROR: Version '{version}' does not contain expected patch tag '{expected_suffix}'",
            file=sys.stderr,
        )
        return 1

    if expected_upstream:
        bare = expected_upstream.lstrip("v")
        if not version.lstrip("v").startswith(bare):
            print(
                f"ERROR: Version '{version}' does not start with upstream '{bare}'",
                file=sys.stderr,
            )
            return 1

    print(f"SMOKE_TEST_PASSED: [{target.name}] {version} ({len(REQUIRED_EXPORTS)} exports verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
