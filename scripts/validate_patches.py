#!/usr/bin/env python3
"""Validate patches/patches.toml, patch file scope, README coverage, and upstream PR states."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_REPO = "MaaAssistantArknights/MaaAssistantArknights"

PATCH_FILE_RE = re.compile(r"^(\d{4})-[a-z0-9][a-z0-9-]*\.patch$")
DIFF_GIT_RE = re.compile(r"^diff --git a/(.+) b/(.+)$")

VALID_CATEGORIES = {"bugfix", "upstream-feature", "protocol-extension", "mixed"}
VALID_UPSTREAM_STATUSES = {"unsubmitted", "open", "merged", "wontfix", "downstream-only"}
REQUIRED_FIELDS = {
    "id",
    "file",
    "category",
    "summary",
    "depends_on",
    "upstream_prs",
    "upstream_issues",
    "upstream_status",
    "drop_when",
    "core_capabilities",
}


def extract_patch_paths(patch_path: Path) -> list[str]:
    paths: list[str] = []
    seen: set[str] = set()
    for line in patch_path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = DIFF_GIT_RE.match(line)
        if not match:
            continue
        for candidate in (match.group(1), match.group(2)):
            if candidate not in seen:
                seen.add(candidate)
                paths.append(candidate)
    return paths


def load_registry(patches_dir: Path) -> list[dict[str, Any]]:
    registry_path = patches_dir / "patches.toml"
    if not registry_path.is_file():
        raise ValueError(f"Missing patch registry: {registry_path}")
    data = tomllib.loads(registry_path.read_text(encoding="utf-8"))
    entries = data.get("patches")
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{registry_path} must contain a non-empty [[patches]] array")
    return entries


def validate_patches(
    patches_dir: Path,
    *,
    allow_non_core_paths: bool = False,
    check_readme: bool = False,
) -> list[dict[str, Any]]:
    entries = load_registry(patches_dir)
    errors: list[str] = []

    disk_files = sorted(p.name for p in patches_dir.glob("*.patch") if p.is_file())
    for name in disk_files:
        if not PATCH_FILE_RE.match(name):
            errors.append(f"Patch filename '{name}' does not match NNNN-slug.patch convention")

    seen_ids: list[str] = []
    seen_files: set[str] = set()

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"patches[{idx}] is not a TOML table")
            continue
        missing = sorted(REQUIRED_FIELDS - set(entry.keys()))
        if missing:
            errors.append(f"patches[{idx}] ({entry.get('id', '?')}) missing required fields: {missing}")
            continue

        pid = entry["id"]
        filename = entry["file"]
        category = entry["category"]
        status = entry["upstream_status"]

        if not isinstance(pid, str) or not re.fullmatch(r"\d{4}", pid):
            errors.append(f"patches[{idx}]: invalid id '{pid}' (must be 4 digits)")
        if not isinstance(filename, str) or not filename.startswith(f"{pid}-") or not filename.endswith(".patch"):
            errors.append(f"patches[{idx}] ({pid}): file '{filename}' must start with '{pid}-' and end with '.patch'")
        if category not in VALID_CATEGORIES:
            errors.append(f"patches[{idx}] ({pid}): invalid category '{category}' (expected {sorted(VALID_CATEGORIES)})")
        if status not in VALID_UPSTREAM_STATUSES:
            errors.append(
                f"patches[{idx}] ({pid}): invalid upstream_status '{status}' (expected {sorted(VALID_UPSTREAM_STATUSES)})"
            )
        if not isinstance(entry["summary"], str) or not entry["summary"].strip():
            errors.append(f"patches[{idx}] ({pid}): summary must be a non-empty string")
        if not isinstance(entry["drop_when"], str) or not entry["drop_when"].strip():
            errors.append(f"patches[{idx}] ({pid}): drop_when must be a non-empty string")

        for list_field, item_type in (
            ("depends_on", str),
            ("upstream_prs", int),
            ("upstream_issues", int),
            ("core_capabilities", str),
        ):
            val = entry[list_field]
            if not isinstance(val, list) or any(not isinstance(item, item_type) or isinstance(item, bool) for item in val):
                errors.append(f"patches[{idx}] ({pid}): {list_field} must be a list of {item_type.__name__}")

        if pid in seen_ids:
            errors.append(f"Duplicate patch id '{pid}' in patches.toml")
        elif seen_ids and pid < seen_ids[-1]:
            errors.append(f"patches.toml is not sorted by id: '{pid}' appears after '{seen_ids[-1]}'")
        seen_ids.append(pid)

        if filename in seen_files:
            errors.append(f"Duplicate patch file '{filename}' in patches.toml")
        seen_files.add(filename)

        if isinstance(entry["depends_on"], list):
            for dep in entry["depends_on"]:
                if dep not in seen_ids[:-1]:
                    errors.append(
                        f"Patch {pid} depends_on '{dep}', which does not appear earlier in patches.toml"
                    )

        patch_path = patches_dir / filename
        if not patch_path.is_file():
            errors.append(f"Patch {pid} references missing file '{filename}'")
            continue

        touched = extract_patch_paths(patch_path)
        if not touched:
            errors.append(f"Patch '{filename}' contains no 'diff --git' file headers")
        elif not allow_non_core_paths:
            outside = [p for p in touched if not p.startswith("src/MaaCore/")]
            if outside:
                errors.append(
                    f"Patch '{filename}' touches paths outside 'src/MaaCore/': {outside}"
                )

    unregistered = sorted(set(disk_files) - seen_files)
    if unregistered:
        errors.append(f"Patch file(s) on disk missing from patches.toml: {unregistered}")

    if check_readme:
        readme_path = patches_dir / "README.md"
        if not readme_path.is_file():
            errors.append(f"Missing {readme_path}")
        else:
            readme_text = readme_path.read_text(encoding="utf-8")
            for entry in entries:
                filename = entry.get("file", "")
                pid = entry.get("id", "")
                if filename and filename not in readme_text:
                    errors.append(f"patches/README.md does not document patch file '{filename}'")
                if pid and f"### {pid}" not in readme_text:
                    errors.append(f"patches/README.md is missing detailed section heading '### {pid} ...'")

    if errors:
        raise ValueError("\n".join(f"- {e}" for e in errors))

    return entries


def check_upstream_prs(entries: list[dict[str, Any]], upstream_repo: str) -> list[dict[str, Any]]:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "maa-core-patches-validator",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    results: list[dict[str, Any]] = []
    for entry in entries:
        for pr_num in entry.get("upstream_prs", []):
            url = f"https://api.github.com/repos/{upstream_repo}/pulls/{pr_num}"
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                results.append(
                    {
                        "patch_id": entry["id"],
                        "patch_file": entry["file"],
                        "pr": pr_num,
                        "state": payload.get("state"),
                        "merged": bool(payload.get("merged")),
                        "merged_at": payload.get("merged_at"),
                        "title": payload.get("title"),
                        "html_url": payload.get("html_url"),
                        "drop_when": entry["drop_when"],
                    }
                )
            except urllib.error.URLError as exc:
                results.append(
                    {
                        "patch_id": entry["id"],
                        "patch_file": entry["file"],
                        "pr": pr_num,
                        "state": "error",
                        "merged": False,
                        "error": str(exc),
                        "drop_when": entry["drop_when"],
                    }
                )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate MaaCore patches registry and scope")
    parser.add_argument("--patches-dir", type=Path, default=REPO_ROOT / "patches")
    parser.add_argument("--allow-non-core-paths", action="store_true")
    parser.add_argument("--check-readme", action="store_true")
    parser.add_argument("--check-upstream-prs", action="store_true")
    parser.add_argument("--upstream-repo", default=UPSTREAM_REPO)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    try:
        entries = validate_patches(
            args.patches_dir,
            allow_non_core_paths=args.allow_non_core_paths,
            check_readme=args.check_readme,
        )
    except ValueError as exc:
        print(f"Patch validation failed:\n{exc}", file=sys.stderr)
        return 1

    if args.check_upstream_prs:
        pr_results = check_upstream_prs(entries, args.upstream_repo)
        if args.as_json:
            print(json.dumps(pr_results, ensure_ascii=False, indent=2))
        else:
            if not pr_results:
                print("No upstream PRs registered in patches.toml.")
            for item in pr_results:
                status = "MERGED" if item.get("merged") else str(item.get("state", "unknown")).upper()
                print(
                    f"- Patch {item['patch_id']} ({item['patch_file']}): "
                    f"PR #{item['pr']} [{status}] {item.get('html_url') or item.get('error', '')}"
                )
        return 0

    print(f"OK: validated {len(entries)} patches in {args.patches_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
