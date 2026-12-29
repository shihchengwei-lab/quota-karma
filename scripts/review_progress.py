"""Derive completion, obligation, material and triage states from recorded evidence."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from case_views import _session, current_findings
from review_identity import digest
from review_plan import active_version


TERMINAL_FINDING_STATES = frozenset({"published", "legacy_published", "disposed"})
OPEN_FINDING_STATES = frozenset({
    "open", "prepared", "approved", "publication_unknown",
    "legacy_prepared_unapproved", "legacy_publication_unknown",
})


def check_attempt(session: dict, bundle_id: str, result_digest: str) -> None:
    if "authorization" not in session:
        return
    attempts = [c for c in session["calls"] if c["bundle_id"] == bundle_id]
    if not attempts:
        raise ValueError("No reserved arc9 call for this bundle.")
    managed = [c for c in attempts if "response_path" in c]
    if managed and not any(c.get("result_digest") == result_digest for c in managed):
        raise ValueError("No matching completed arc9 response for this reserved attempt.")


def _runtime_states(part: dict, states: dict) -> None:
    """Replay observations separately from the immutable independent results."""
    results = {r["id"] for r in part["results"]}
    seen = set()
    events = part.get("runtime_evidence", [])
    if not isinstance(events, list):
        raise ValueError("Expected a runtime evidence history")
    reports = set()
    for event in events:
        body = {k: event[k] for k in ("result_id", "report", "sha256", "observations")}
        if (event["id"] != digest(body) or event["id"] in seen
                or event["result_id"] not in results or not datetime.fromisoformat(event["at"]).tzinfo
                or not re.fullmatch(r"[0-9a-f]{64}", event["sha256"])
                or not event["report"].startswith("review-materials/") or event["report"] in reports):
            raise ValueError("Invalid runtime evidence record")
        seen.add(event["id"])
        reports.add(event["report"])
        observations = event["observations"]
        if not isinstance(observations, list) or not observations:
            raise ValueError("Expected a nonempty list of runtime observations")
        keys = set()
        for item in observations:
            if not isinstance(item, dict) or set(item) != {"id", "outcome", "evidence"}:
                raise ValueError("Each observation needs id, outcome and evidence")
            key, outcome, evidence = item["id"], item["outcome"], item["evidence"]
            prior = states.get(key) if isinstance(key, str) else None
            if (not prior or key in keys or prior["kind"] == "not_applicable"
                    or prior.get("result_id", event["result_id"]) != event["result_id"]
                    or prior.get("outcome") in ("matched", "reproduced")):
                raise ValueError(f"Cannot supplement obligation {key}")
            keys.add(key)
            if outcome not in ("matched", "reproduced", "unverified"):
                raise ValueError("Expected matched, reproduced or unverified")
            if not isinstance(evidence, str) or not evidence.strip():
                raise ValueError("Describe the observation or the missing check")
            states[key] = {"kind": "pending" if outcome == "unverified" else "settled",
                           "outcome": outcome, "evidence": evidence,
                           "result_id": event["result_id"], "runtime_id": event["id"]}


def get_result(slice_: dict[str, Any], result_id: str) -> dict[str, Any]:
    for item in slice_["results"]:
        if item["id"] == result_id:
            return item
    raise ValueError(f"Unknown result: {result_id}")


def settled_ids(part: dict, result_id: str) -> set[str]:
    # An incomplete follow-up blocks completion but cannot invalidate an older finding's source.
    original = {item["id"] for item in get_result(part, result_id)["settlements"]}
    return original | {entry["id"] for entry in obligation_view(part)
                       if entry["state"]["kind"] == "settled" and entry["state"]["result_id"] == result_id}


def obligation_view(part: dict) -> list[dict]:
    """Plan order is authoritative. Later observations never rewrite a result."""
    states = {}
    for definition in active_version(part)["plan"]["obligations"]:
        key = definition["id"]
        if key in states:
            raise ValueError("Duplicate obligation")
        if definition["decision"] == "required":
            states[key] = {"kind": "pending"}
        elif definition["decision"] == "not_applicable":
            states[key] = {"kind": "not_applicable", "basis": definition["basis"]}
        else:
            raise ValueError("Invalid obligation decision")
    for result in part["results"]:
        for item in result["settlements"]:
            key, evidence = item["id"], item["evidence"]
            if states.get(key, {}).get("kind") != "pending":
                raise ValueError(f"Cannot settle obligation {key}")
            if not isinstance(evidence, str) or not evidence.strip():
                raise ValueError("A settlement requires evidence")
            states[key] = {"kind": "settled", "result_id": result["id"], "evidence": evidence}
    _runtime_states(part, states)
    return [{"id": key, "state": state} for key, state in states.items()]


def triage_view(session: dict, result: dict) -> dict:
    # The result owns the original observation references, even when a later result revises one.
    ids = sorted(f["id"] for f in session["findings"] if f["source"]["result_id"] == result["id"])
    decision = result.get("triage", {})
    if decision.get("kind") == "no_finding":
        if (ids or "finding_ids" in decision or not isinstance(decision.get("basis"), str)
                or not decision["basis"].strip()):
            raise ValueError("Invalid no-finding decision")
        return decision
    return {"kind": "findings", "finding_ids": ids} if ids else {"kind": "untriaged"}


def export_view(part: dict, export: dict) -> dict:
    """A result consumes exactly its own issued bundle."""
    if export["state"]["kind"] == "issued":
        for result in part["results"]:
            if result["bundle_id"] == export["id"]:
                return {**export, "state": {**export["state"], "kind": "consumed", "result_id": result["id"]}}
    return export


def stop_view(status: dict) -> dict | None:
    if status["kind"] != "user_stopped":
        return None
    return {"stage": "review", "reason": status["reason"], "at": status["at"]}


def materialize(view: dict) -> dict:
    """Restore v2.2 projections on a detached copy for CLI output and persistence."""
    for part in view["slices"]:
        part["exports"] = [export_view(part, export) for export in part["exports"]]
        part["obligations"] = obligation_view(part)
        for result in part["results"]:
            result["triage"] = triage_view(view, result)
    return view


def pending_work(session: dict, *, settling: tuple[str, ...] = ()) -> list[str]:
    pending = []
    for part in session["slices"]:
        if not part["results"]:
            pending.append(f"{part['id']}: independent review")
        pending.extend(item["id"] for item in obligation_view(part) if item["state"]["kind"] == "pending")
        pending.extend(item["id"] for item in part["results"]
                       if triage_view(session, item)["kind"] == "untriaged")
    resolved = set(settling)
    for comment in session.get("comments", []):
        if comment["kind"] in {"published", "manual"}:
            resolved.update(comment["finding_ids"])
    pending.extend(item["id"] for item in current_findings(session)
                   if item.get("state", {}).get("kind", "open") in OPEN_FINDING_STATES
                   and item["id"] not in resolved)
    return pending


def maybe_complete(case: dict[str, Any], *, at: str | None = None) -> bool:
    session = _session(case)
    if session["status"]["kind"] != "reviewing" or pending_work(session):
        return False
    session["status"] = {"kind": "completed", "at": at or datetime.now(timezone.utc).isoformat()}
    return True
