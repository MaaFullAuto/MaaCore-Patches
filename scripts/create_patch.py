#!/usr/bin/env python3
"""Export a numbered src/MaaCore/ patch from work/maa into patches/."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def capture_git(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="Export a numbered MaaCore patch")
    parser.add_argument("--name", required=True, help="Short descriptive English slug for the patch")
    parser.add_argument("--work-dir", type=Path, default=REPO_ROOT / "work")
    parser.add_argument("--commit-ref", default="HEAD")
    parser.add_argument("--from-working-tree", action="store_true")
    parser.add_argument("--allow-non-core-paths", action="store_true")
    args = parser.parse_args()

    maa_dir = (args.work_dir / "maa").resolve()
    patches_dir = REPO_ROOT / "patches"

    if not (maa_dir / ".git").exists():
        print(
            f"ERROR: Worktree not found at {maa_dir}. Run `python scripts/build_core.py --prepare-only` first.",
            file=sys.stderr,
        )
        return 1

    slug = re.sub(r"[^a-z0-9]+", "-", args.name.strip().lower()).strip("-")
    if not slug:
        print(f"ERROR: Patch name '{args.name}' produces an empty slug.", file=sys.stderr)
        return 1

    patches_dir.mkdir(parents=True, exist_ok=True)
    existing_nums = []
    for patch in patches_dir.glob("*.patch"):
        match = re.match(r"^(\d{4})-", patch.name)
        if match:
            existing_nums.append(int(match.group(1)))
    next_id = f"{(max(existing_nums) + 1) if existing_nums else 1:04d}"
    output_path = patches_dir / f"{next_id}-{slug}.patch"

    if args.from_working_tree:
        changed = [line for line in capture_git(["diff", "--name-only"], maa_dir).splitlines() if line]
        if not changed:
            print(f"ERROR: No unstaged changes found in {maa_dir}.", file=sys.stderr)
            return 1
        patch_text = capture_git(["diff", "--binary"], maa_dir)
    else:
        changed = [
            line
            for line in capture_git(["diff-tree", "--no-commit-id", "--name-only", "-r", args.commit_ref], maa_dir).splitlines()
            if line
        ]
        if not changed:
            print(f"ERROR: Commit {args.commit_ref} has no file changes.", file=sys.stderr)
            return 1
        patch_text = capture_git(["format-patch", "-1", "--stdout", args.commit_ref], maa_dir)

    if not args.allow_non_core_paths:
        outside = [p for p in changed if not p.startswith("src/MaaCore/")]
        if outside:
            print(
                f"ERROR: Changed files outside 'src/MaaCore/': {outside}. "
                "Split the commit or pass --allow-non-core-paths.",
                file=sys.stderr,
            )
            return 1

    output_path.write_text(patch_text, encoding="utf-8", newline="\n")
    print(f"Exported patch: {output_path}")
    print(f"Next steps: register id='{next_id}' in patches/patches.toml, document it in patches/README.md,")
    print("and run `python scripts/validate_patches.py --check-readme`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
