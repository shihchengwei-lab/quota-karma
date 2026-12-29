"""Review coverage, slice access and plan revisions."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from review_identity import digest


BOUNDARIES = ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")


def _obligation_definitions(raw: dict[str, Any], slice_id: str) -> list[dict[str, str]]:
    decisions = raw.get("boundaries")
    if not isinstance(decisions, dict) or set(decisions) != set(BOUNDARIES):
        raise ValueError(f"Slice {slice_id} must address all five behavior boundaries")
    definitions = []
    for category in BOUNDARIES:
        decision = decisions[category]
        if not isinstance(decision, dict) or decision.get("decision") not in {"required", "not_applicable"}:
            raise ValueError(f"Slice {slice_id}: mark {category} required or not_applicable")
        basis = decision.get("basis")
        if not isinstance(basis, str) or not basis.strip():
            raise ValueError(f"Slice {slice_id}: provide a basis for {category}")
        obligation_id = f"{slice_id}:{category}"
        definitions.append({
            "id": obligation_id, "category": category,
            "decision": decision["decision"], "basis": basis.strip(),
        })
    return definitions


def normalize_plan(plan: dict[str, Any], changed_files: list[dict[str, str]]) -> list[dict[str, Any]]:
    raw_slices = plan.get("slices") if isinstance(plan, dict) else None
    if not isinstance(raw_slices, list) or not raw_slices:
        raise ValueError("A plan requires at least one slice")
    expected, assigned, ids, normalized = {item["path"] for item in changed_files}, set(), set(), []
    for raw in raw_slices:
        if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not raw["id"].strip():
            raise ValueError("Each slice requires an ID")
        slice_id = raw["id"].strip()
        if slice_id in ids:
            raise ValueError(f"Duplicate slice: {slice_id}")
        ids.add(slice_id)
        paths = raw.get("paths")
        if not isinstance(paths, list) or not paths or any(not isinstance(path, str) for path in paths):
            raise ValueError(f"Missing paths for slice {slice_id}")
        paths = sorted(set(path.replace("\\", "/").strip("/") for path in paths))
        overlap, unknown = assigned.intersection(paths), set(paths).difference(expected)
        if overlap:
            raise ValueError(f"Paths assigned twice: {', '.join(sorted(overlap))}")
        if unknown:
            raise ValueError(f"Unexpected paths: {', '.join(sorted(unknown))}")
        assigned.update(paths)
        dependencies = raw.get("dependencies", [])
        if not isinstance(dependencies, list):
            raise ValueError(f"Expected a dependency list for slice {slice_id}")
        clean_dependencies = []
        for item in dependencies:
            if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not isinstance(item.get("role"), str):
                raise ValueError(f"A dependency for slice {slice_id} requires a path and role")
            clean_dependencies.append({"path": item["path"].replace("\\", "/"), "role": item["role"].strip()})
        obligations = _obligation_definitions(raw, slice_id)
        version = {"revision": 1, "plan": {
            "paths": paths,
            "dependencies": sorted(clean_dependencies, key=lambda item: (item["path"], item["role"])),
            "obligations": obligations,
        }}
        version["id"] = digest(version)
        normalized.append({
            "id": slice_id, "active_revision": 1, "versions": [version],
            "exports": [], "results": [],
        })
    missing = expected.difference(assigned)
    if missing:
        raise ValueError(f"Missing changed paths: {', '.join(sorted(missing))}")
    return sorted(normalized, key=lambda item: item["id"])


def get_slice(session: dict[str, Any], slice_id: str) -> dict[str, Any]:
    for item in session["slices"]:
        if item["id"] == slice_id:
            return item
    raise ValueError(f"Unknown slice: {slice_id}")


def active_version(slice_: dict[str, Any]) -> dict[str, Any]:
    for version in slice_["versions"]:
        if version["revision"] == slice_["active_revision"]:
            return version
    raise ValueError(f"Missing active revision for {slice_['id']}")


def plan_identity(slices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"id": item["id"], "version": active_version(item)} for item in slices]


def revise_plan(session, plan):
    replacement = normalize_plan(plan, session["changed_files"])
    current_by_id = {x["id"]: x for x in session["slices"]}
    replacement_by_id = {x["id"]: x for x in replacement}
    if set(current_by_id) != set(replacement_by_id):
        raise ValueError("Keep slice IDs unchanged when revising")
    revisions = {}
    for slice_id, current in current_by_id.items():
        incoming_plan = active_version(replacement_by_id[slice_id])["plan"]
        if active_version(current)["plan"] == incoming_plan:
            continue
        live_exports = [item for item in current["exports"] if item["slice_revision"] == current["active_revision"]
                        and item["state"]["kind"] != "aborted"]
        if live_exports or current["results"]:
            raise ValueError(f"Slice {slice_id} has issued materials")
        revision = current["active_revision"] + 1
        version = {"revision": revision, "plan": deepcopy(incoming_plan)}
        version["id"] = digest(version)
        revisions[slice_id] = version
    # Keep the original plan intact if any later slice rejects the revision.
    changed = []
    for slice_id, version in revisions.items():
        current = current_by_id[slice_id]
        current["versions"].append(version)
        current["active_revision"] = version["revision"]
        changed.append({"slice_id": slice_id, "revision": version["revision"]})
    if revisions:
        session["plan_digest"] = digest(plan_identity(session["slices"]))
    return {"session_id": session["id"], "changed": changed}
