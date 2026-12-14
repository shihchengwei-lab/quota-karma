"""Canonical review-material representation shared with arc9."""

from __future__ import annotations

import hashlib
import json
from typing import Any


CONTRACT_VERSION = "arc9-materials-v2"


def canonical_materials(materials: dict[str, Any]) -> dict[str, Any]:
    """Return the one representation used for export, identity and Arc9 replay."""
    if not isinstance(materials, dict):
        raise ValueError("Expected a materials object")
    scope = materials.get("scope")
    files = materials.get("files")
    text = materials.get("text")
    omitted = materials.get("omitted_paths", [])
    if not isinstance(scope, list) or any(not isinstance(path, str) or not path for path in scope):
        raise ValueError("Expected a list of scope paths")
    if not isinstance(files, dict) or any(not isinstance(path, str) or not isinstance(value, str)
                                          for path, value in files.items()):
        raise ValueError("Expected a map of filenames to UTF-8 text")
    if not isinstance(text, str):
        raise ValueError("Expected text in materials.text")
    if not isinstance(omitted, list) or any(not isinstance(path, str) for path in omitted):
        raise ValueError("Expected a list of omitted paths")
    normalized_scope = sorted(set(path.replace("\\", "/") for path in scope))
    normalized_omitted = sorted(set(path.replace("\\", "/") for path in omitted))
    return {
        "scope": normalized_scope,
        "omitted_paths": normalized_omitted,
        "text": text,
        "files": {path: files[path] for path in normalized_scope if path in files},
    }


def canonical_bytes(materials: dict[str, Any]) -> bytes:
    # Match arc9.review_materials exactly; this byte representation is the
    # cross-process identity, not merely an internal compact serialization.
    return json.dumps(canonical_materials(materials), sort_keys=True).encode("utf-8")


def materials_sha256(materials: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_bytes(materials)).hexdigest()
