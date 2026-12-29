"""Stable PR, revision and content identities. No workspace or transport dependencies."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


COMMIT = re.compile(r"[0-9a-f]{40}")
PR_URL = re.compile(
    r"^https://github\.com/(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)/pull/(?P<number>[1-9]\d*)/?$",
    re.IGNORECASE,
)


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_pr_url(value: str) -> str:
    value = value.split("#", 1)[0].split("?", 1)[0].rstrip("/")
    match = PR_URL.fullmatch(value)
    if match is None:
        raise ValueError(f"Invalid GitHub PR URL: {value}")
    return f"https://github.com/{match['owner'].lower()}/{match['repo'].lower()}/pull/{match['number']}"


def changed_files_manifest(items: list[dict[str, Any]]) -> list[dict[str, str]]:
    normalized, seen = [], set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not item["path"].strip():
            raise ValueError("Each changed file requires a path")
        path = item["path"].replace("\\", "/").strip("/")
        status = item.get("status")
        if status not in {"added", "modified", "removed", "renamed", "copied", "changed"}:
            raise ValueError(f"Invalid change status for {path}")
        if path in seen:
            raise ValueError(f"Duplicate changed file: {path}")
        seen.add(path)
        entry = {"path": path, "status": status}
        if item.get("previous_filename"):
            entry["previous_filename"] = item["previous_filename"]
        normalized.append(entry)
    if not normalized:
        raise ValueError("A session requires the full changed file inventory")
    return sorted(normalized, key=lambda item: item["path"])


def session_id(pr_url: str, base: str, head: str, changed_files: list[dict[str, Any]]) -> str:
    return digest({
        "pr_url": normalize_pr_url(pr_url), "base": base, "head": head,
        "changed_files": changed_files_manifest(changed_files),
    })
