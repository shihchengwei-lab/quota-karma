"""Pair a checked release with a compatible private registry under the case writer lock."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import uuid4

import follow_up
from case_views import render_views
from releases import installed, reviewing, version
from review_registry import validate_registry
from workspace import (CORE, PENDING, REGISTRY, SETTINGS, as_json, inside, parse_settings,
                       read_settings, registry_lock, separate_root, write_file)


def _registry(contents: bytes, *, reading_history=False) -> dict:
    data = json.loads(contents.decode("utf-8-sig"))
    issues = validate_registry(data, reading_history=reading_history)
    if issues:
        raise ValueError(f"Cannot update this registry. {issues[0]['field']} {issues[0]['message']}")
    return data


def _migrate(data: dict) -> dict:
    data.setdefault("generation", 0)
    for case in data["cases"]:
        if case.get("lifecycle") is not None:
            case["lifecycle"] = follow_up.project(case["lifecycle"])
    return data


def _compatible_copy(original: bytes) -> tuple[dict, bytes]:
    data = _registry(original, reading_history=True)
    if reviewing(data):
        raise ValueError("Review in progress. Defer the update.")
    if "generation" in data and not any(
            (case.get("lifecycle") or {}).get("outcome") == "confirmed" for case in data["cases"]):
        return data, original
    migrated = _migrate(json.loads(original.decode("utf-8-sig")))
    candidate = as_json(migrated).encode()
    checked = _registry(candidate)
    # Compare every historical and unknown field, including types, order of cases,
    # pending work, references and approvals. Strict validation already checked
    # the generated outcome. Ignore only that projection and the missing default.
    data.setdefault("generation", 0)
    for old, new in zip(data["cases"], checked["cases"]):
        if old.get("lifecycle") and new.get("lifecycle"):
            old["lifecycle"]["outcome"] = new["lifecycle"]["outcome"]
    if as_json(checked) != as_json(data):
        raise ValueError("Migration changed case history or workspace metadata.")
    return checked, candidate


def _source_release(root: Path, settings: dict) -> dict:
    release = installed(settings)
    if release is None:
        raise ValueError("Development workspaces use Git. Do not install a release over this checkout.")
    if inside(root, PENDING).exists():
        raise ValueError("Run setup.py recover before retrying this update.")
    if Path(settings["core_path"]).parent != CORE.parent:
        raise ValueError("Place the candidate beside the current release in the same installation directory.")
    return release


def update_source(root: Path) -> dict:
    root = separate_root(root, CORE.parent)
    release = _source_release(root, read_settings(root))
    if reviewing(_registry(inside(root, REGISTRY).read_bytes(), reading_history=True)):
        raise ValueError("Review in progress. Defer the update.")
    return release


def _hash(content: bytes) -> str:
    return sha256(content).hexdigest()


def _require_unchanged(root: Path, original: dict[str, bytes]) -> None:
    if any(inside(root, key).read_bytes() != contents for key, contents in original.items()):
        raise ValueError("Workspace changed during validation. Retry with the current files.")


def _backup(root: Path, old: dict[str, bytes], new: dict[str, bytes]) -> Path:
    name = f"backups/{uuid4().hex}"
    backup = inside(root, name)
    backup.mkdir(parents=True)
    record = {"backup": name, "files": {}}
    for key, contents in old.items():
        path = inside(root, backup / key)
        write_file(path, contents)
        if path.read_bytes() != contents:
            raise ValueError("Backup verification failed. No data was migrated.")
        record["files"][key] = {"old": _hash(contents), "new": _hash(new[key])}
    _require_unchanged(root, old)
    write_file(inside(root, PENDING), as_json(record))
    return backup


def _restore_locked(root: Path) -> Path:
    marker = inside(root, PENDING)
    record = json.loads(marker.read_text(encoding="utf-8"))
    if not re.fullmatch("backups/[a-f0-9]{32}", record["backup"]):
        raise ValueError("Invalid recovery record. Keep the backup for inspection.")
    backup = inside(root, record["backup"])
    restore = {}
    for key in (REGISTRY, SETTINGS):
        before = inside(root, backup / key).read_bytes()
        target = inside(root, key)
        hashes = record["files"][key]
        current = _hash(target.read_bytes())
        if _hash(before) != hashes["old"] or current not in (hashes["old"], hashes["new"]):
            raise ValueError("Backup or live data changed. Keep both copies for manual recovery.")
        if key == SETTINGS and installed(parse_settings(before)) is None:
            raise ValueError("The backup does not identify the previous installed release.")
        if current != hashes["old"]:
            restore[target] = before
    for path, contents in restore.items():
        write_file(path, contents, replace=True)
    marker.unlink()
    return backup


def recover(root: Path) -> dict:
    root = separate_root(root)
    if not inside(root, PENDING).is_file():
        raise ValueError("No interrupted migration to recover.")
    with registry_lock(root):
        backup = _restore_locked(root)
        return {"status": "restored", "core_path": read_settings(root)["core_path"], "backup": str(backup)}


def activate(root: Path, release: dict) -> dict:
    """One atomic pointer change for compatible data. Journal only an actual migration."""
    root = separate_root(root, CORE.parent)
    read_settings(root)
    with registry_lock(root):
        # The review may have started or another upgrade may have finished during preflight.
        original = {key: inside(root, key).read_bytes() for key in (SETTINGS, REGISTRY)}
        settings = parse_settings(original[SETTINGS])
        old = _source_release(root, settings)
        if old["repository"] != release["repository"] or version(release["tag"]) <= version(old["tag"]):
            raise ValueError("Choose a newer release from the installed repository.")
        if not inside(root, settings["strategy"]).is_file() or not inside(root, "AGENTS.md").is_file():
            raise ValueError("Restore the workspace instructions and selected strategy first.")
        data, payload = _compatible_copy(original[REGISTRY])
        for name, text in render_views(data).items():
            if inside(root, name).read_text(encoding="utf-8") != text:
                raise ValueError(f"Check {name} with the current core before updating.")
        settings.update(core_path=str(CORE), release=release)
        installed(settings)
        next_files = {SETTINGS: as_json(settings).encode(), REGISTRY: payload}
        _require_unchanged(root, original)
        backup = None
        if payload != original[REGISTRY]:
            backup = _backup(root, original, next_files)
        try:
            if backup:
                write_file(inside(root, REGISTRY), payload, replace=True)
                if inside(root, REGISTRY).read_bytes() != payload:
                    raise ValueError("Migrated registry failed verification.")
                _require_unchanged(root, {SETTINGS: original[SETTINGS]})
            write_file(inside(root, SETTINGS), next_files[SETTINGS], replace=True)
            if backup:
                inside(root, PENDING).unlink()
        except BaseException:
            if backup:
                _restore_locked(root)
            raise
        return {"status": "updated", "previous": old["tag"], "current": release["tag"],
                "core_path": str(CORE), "workspace": str(root), "cases": len(data["cases"]),
                "schema_version": data["schema_version"], "backup": str(backup) if backup else None}
