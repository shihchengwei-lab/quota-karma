"""Authorize review attempts, bind them to issued materials and verify results before recording."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from arc9_bridge import validate_timeout
from materials_contract import CONTRACT_VERSION, canonical_bytes as material_bytes, materials_sha256
from review_identity import digest, file_sha256
from review_plan import get_slice
from review_progress import check_attempt, export_view, obligation_view, triage_view


def renew_authorization(session, grant: dict) -> dict:
    """Replace approval terms on this revision without resetting the spent count."""
    previous = session.get("authorization")
    if not previous or any(p["user_event"] == grant["user_event"]
                           for p in [previous, *session.get("prior_authorizations", [])]):
        raise ValueError("Renewal requires a new user decision for this review.")
    if (session["base"], session["head"]) != (grant["base"], grant["head"]):
        raise ValueError("Authorization cannot change the pinned revisions.")
    if grant["max_calls"] < len(session["calls"]):
        raise ValueError("The new total is below the calls already reserved.")
    session.setdefault("prior_authorizations", []).append(previous)
    session["authorization"] = deepcopy(grant)
    return {"remaining": grant["max_calls"] - len(session["calls"])}


def value_context(session) -> dict:
    evidence = {"calls": session.get("calls", []), "plan": session["plan_digest"],
                "results": [part.get("results", []) for part in session["slices"]]}
    return {"calls_seen": len(evidence["calls"]), "answers": digest(evidence)}


def assess_value(session, record: dict, snapshot: str) -> dict:
    context = value_context(session)
    if record.get("snapshot") != snapshot or any(record.get(k) != v for k, v in context.items()):
        raise ValueError("Review value must reference the discussion and answers actually assessed.")
    session["review_value"] = deepcopy(record)
    return deepcopy(session["review_value"])


def reserve_call(session, pr_url, material, slice_id: str, bundle_id: str, settings: dict,
                 *, timeout_seconds: int | None = None, value_snapshot: str | None = None) -> tuple[dict, bytes]:
    """Reserve one attempt and return the exact checked bytes, never a path to reread."""
    grant = session.get("authorization")
    if not grant or grant["arc9"] != settings:
        raise ValueError("Missing authorization or changed arc9 settings. Ask again.")
    if len(session["calls"]) >= grant["max_calls"]:
        raise ValueError("Authorized arc9 call limit reached.")
    current = get_slice(session, slice_id)
    export = next((i for i in current["exports"] if i["id"] == bundle_id), None)
    if not export or export_view(current, export)["state"]["kind"] != "issued":
        raise ValueError("An issued bundle is required.")
    import review_value
    value = session.get("review_value", {})
    review_value.require(value, pr_url, session["base"], session["head"])
    if (not value_snapshot or value.get("snapshot") != value_snapshot
            or any(value.get(k) != v for k, v in value_context(session).items())):
        raise ValueError("Reassess review value after changed discussion or a previous arc9 attempt.")
    path = material(export["output"])
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != export["state"]["output_sha256"]:
        raise ValueError("Bundle contents changed.")
    packet = json.loads(payload)
    if (not isinstance(packet, dict) or set(packet) != {"request", "materials"}
            or not isinstance(packet["request"], str) or not packet["request"].strip()
            or digest(packet["materials"]) != export["payload_digest"]
            or materials_sha256(packet["materials"]) != export["materials_sha256"]):
        raise ValueError("The issued request or materials are incomplete.")
    item = {"index": len(session["calls"]) + 1, "bundle_id": bundle_id, "grant": digest(grant),
            "review_value": deepcopy(value),
            "at": datetime.now(timezone.utc).isoformat()}
    if timeout_seconds is not None:
        validate_timeout(timeout_seconds)
        item["timeout_seconds"] = timeout_seconds
        item["response_path"] = f"review-materials/arc9/{session['id']}/{item['index']}.json"
        if material(item["response_path"]).exists():
            raise ValueError("An answer already occupies this attempt's response path.")
    elif any(c["bundle_id"] == bundle_id and "response_path" in c for c in session["calls"]):
        raise ValueError("Keep using the managed arc9 handoff for this bundle.")
    session["calls"].append(item)
    receipt = {**item, "input": export["output"], "remaining": grant["max_calls"] - item["index"]}
    return receipt, payload


def reserve_export(session, slice_id: str, materials: dict[str, Any], output: str,
                   *, max_bytes: int = 500_000) -> tuple[dict, bool]:
    slice_ = get_slice(session, slice_id)
    if len(material_bytes(materials)) > max_bytes:
        raise ValueError("Slice too large. Replan without truncating")
    base = {
        "session_id": session["id"], "slice_id": slice_id,
        "slice_revision": slice_["active_revision"], "payload_digest": digest(materials),
        "materials_sha256": materials_sha256(materials), "contract_version": CONTRACT_VERSION,
        "output": output,
    }
    compatible = [item for item in slice_["exports"] if all(item.get(key) == value for key, value in base.items())]
    for export in reversed(compatible):
        if export["state"]["kind"] in {"pending_export", "issued"}:
            return deepcopy(export_view(slice_, export)), False
    attempt = max((item.get("attempt", 0) for item in compatible), default=0) + 1
    identity = {**base, "attempt": attempt}
    export = {"id": digest(identity), **identity, "state": {"kind": "pending_export"}}
    slice_["exports"].append(export)
    return export, True


def finalize_export(session, material, slice_id: str, bundle_id: str, output: Path) -> tuple[dict, bool]:
    slice_ = get_slice(session, slice_id)
    export = next((item for item in slice_["exports"] if item["id"] == bundle_id), None)
    if export is not None:
        view = export_view(slice_, export)
        if view["state"]["kind"] == "consumed":
            return deepcopy(view), False
    if export is None or export["state"]["kind"] not in {"pending_export", "issued"}:
        raise ValueError("Expected a pending export")
    output = material(output)
    if output != material(export["output"]) or not output.is_file():
        raise ValueError("Missing or misplaced export file")
    try:
        written = json.loads(output.read_text(encoding="utf-8"))
        written_hash = materials_sha256(written["materials"])
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("Unverifiable export file") from exc
    if written_hash != export["materials_sha256"] or digest(written["materials"]) != export["payload_digest"]:
        raise ValueError("Export differs from reservation")
    export["state"] = {"kind": "issued", "output_sha256": file_sha256(output)}
    for previous in slice_["exports"]:
        if (previous["id"] != export["id"] and previous["slice_revision"] == export["slice_revision"]
                and export_view(slice_, previous)["state"]["kind"] == "issued"):
            previous["state"] = {"kind": "superseded", "replacement_id": export["id"]}
    return export, True


def abort_export(session, slice_id: str, bundle_id: str, reason: str) -> dict[str, Any]:
    export = next((item for item in get_slice(session, slice_id)["exports"] if item["id"] == bundle_id), None)
    if export is None or export["state"]["kind"] != "pending_export":
        raise ValueError("Only pending exports can be aborted")
    export["state"] = {"kind": "aborted", "reason": reason.strip() or "export failed"}
    return export


def ingest(session, slice_id: str, bundle_id: str, result: dict[str, Any],
           settlements: list[dict[str, str]]) -> tuple[dict, bool]:
    slice_ = get_slice(session, slice_id)
    export = next((item for item in slice_["exports"] if item["id"] == bundle_id), None)
    if export is None or export["state"]["kind"] != "issued":
        raise ValueError("No issued bundle for this session and slice")
    result_digest = digest(result)
    check_attempt(session, bundle_id, result_digest)
    actual_hash = (result.get("snapshot") or {}).get("materials_sha256")
    if (result.get("status") != "completed" or actual_hash != export["materials_sha256"]
            or not isinstance(result.get("answer"), str) or not result["answer"].strip()):
        raise ValueError("arc9 result does not match the issued materials")
    normalized = []
    for item in settlements:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError("A settlement requires an obligation ID")
        evidence = item.get("evidence")
        normalized.append({"id": item["id"], "evidence": evidence.strip() if isinstance(evidence, str) else ""})
    body = {"bundle_id": bundle_id, "result_digest": result_digest, "settlements": normalized}
    record_id = digest(body)
    existing = next((item for item in slice_["results"] if item["id"] == record_id), None)
    if existing is not None:
        # A previous write may have succeeded before its caller got the receipt.
        return deepcopy({**existing, "triage": triage_view(session, existing)}), False
    if export_view(slice_, export)["state"]["kind"] == "consumed":
        raise ValueError("A different result already consumed this bundle")
    record = {"id": record_id, **body}
    updated = [*slice_["results"], record]
    # Validate the proposed set before changing the live session.
    obligation_view({**slice_, "results": updated})
    slice_["results"] = updated
    return {**record, "triage": triage_view(session, record)}, True
