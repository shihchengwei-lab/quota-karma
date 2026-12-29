"""Single writer for pinned PR reviews in a private workspace."""

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import disclosure
import follow_up
from workspace import Workspace, REGISTRY, as_json
from case_views import (_review_sessions, _session, public_comments, check_view_targets,
                        formal_comments, pending_publications, private_referral_only, refresh_views,
                        current_findings, retired_draft, superseded_ids)
from arc9_bridge import validate_timeout
from finding_evidence import required_text, technical_evidence
from review_policy import require_policy, require_public_policy
from materials_contract import CONTRACT_VERSION, canonical_bytes as material_bytes, materials_sha256


SCHEMA_VERSION = 3
WORKFLOW_VERSION = "2.5"
SESSION_SCHEMA_VERSION = 2
COMMIT = re.compile(r"[0-9a-f]{40}")
PR_URL = re.compile(
    r"^https://github\.com/(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)/pull/(?P<number>[1-9]\d*)/?$",
    re.IGNORECASE,
)
BOUNDARIES = ("success", "error", "stale_state", "alternate_key_or_variant", "ordering")
TERMINAL_FINDING_STATES = frozenset({"published", "legacy_published", "disposed"})
OPEN_FINDING_STATES = frozenset({
    "open", "prepared", "approved", "publication_unknown",
    "legacy_prepared_unapproved", "legacy_publication_unknown",
})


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


def _changed_files(items: list[dict[str, Any]]) -> list[dict[str, str]]:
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
        "changed_files": _changed_files(changed_files),
    })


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


def _normalize_plan(plan: dict[str, Any], changed_files: list[dict[str, str]]) -> list[dict[str, Any]]:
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


def _slice(session: dict[str, Any], slice_id: str) -> dict[str, Any]:
    for item in session["slices"]:
        if item["id"] == slice_id:
            return item
    raise ValueError(f"Unknown slice: {slice_id}")


def _active_version(slice_: dict[str, Any]) -> dict[str, Any]:
    for version in slice_["versions"]:
        if version["revision"] == slice_["active_revision"]:
            return version
    raise ValueError(f"Missing active revision for {slice_['id']}")


def _finding(session: dict[str, Any], finding_id: str) -> dict[str, Any]:
    for item in session["findings"]:
        if item["id"] == finding_id:
            return item
    raise ValueError(f"Unknown finding: {finding_id}")


def _result(slice_: dict[str, Any], result_id: str) -> dict[str, Any]:
    for item in slice_["results"]:
        if item["id"] == result_id:
            return item
    raise ValueError(f"Unknown result: {result_id}")


def _plan_identity(slices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"id": item["id"], "version": _active_version(item)} for item in slices]


def _finding_identity(finding: dict[str, Any]) -> dict[str, Any]:
    return {"source": finding["source"], "report_digest": finding["report_digest"], "channel": finding["channel"]}


def _validate_revisions(sessions):
    """Every edge points forward within one PR. A version has at most one predecessor and successor."""
    older, newer, known = set(), set(), {}
    for session in sessions:
        sid = session["id"]
        for finding in session["findings"]:
            if finding["channel"] == "technical":
                key = (sid, finding["id"])
                if key in known:
                    raise ValueError("Ambiguous finding reference.")
                known[key] = (len(known), finding)
        if "finding_revisions" not in session:
            continue
        links = session["finding_revisions"]
        if not isinstance(links, list) or not links:
            raise ValueError("Expected a nonempty list of finding revisions.")
        for link in links:
            previous = (link["previous_session"], link["previous"])
            current = (sid, link["current"])
            if (previous not in known or current not in known or known[previous][0] >= known[current][0]
                    or previous in older or current in newer):
                raise ValueError("Expected one later version of a technical finding in this PR.")
            if previous[0] == sid:
                state = known[previous][1].get("state", {})
                if (state.get("kind") in {"published", "publication_unknown", "legacy_published", "legacy_publication_unknown"}
                        or state.get("disposition") == "handled_by_reviewer"):
                    raise ValueError("Cannot revise a delivered or pending finding in place.")
            for field in ("basis", "at"):
                required_text(link, field)
            body = {k: v for k, v in link.items() if k != "id"}
            if link["id"] != digest([sid, body]):
                raise ValueError("Changed finding revision.")
            older.add(previous)
            newer.add(current)


def _with_revision(case, session, previous_session, previous, current, basis):
    """Validate the complete chain before changing the stored observations."""
    if not isinstance(basis, str) or not basis.strip():
        raise ValueError("Explain why these versions describe one finding.")
    record = dict(previous_session=previous_session, previous=previous, current=current,
                  basis=basis.strip(), at=datetime.now(timezone.utc).isoformat())
    link = dict(id=digest([session["id"], record]), **record)
    links = [*session.get("finding_revisions", []), link]
    candidate = dict(session, finding_revisions=links)
    _validate_revisions([candidate if s["id"] == session["id"] else s for s in _review_sessions(case)])
    return links


def _matches_report(finding: dict, report: dict, url: str, session: dict) -> bool:
    # Pre-existing public records pinned the full report, including the draft.
    if finding["channel"] == "technical":
        report = technical_evidence(report, url, session)
    return digest(report) == finding["report_digest"]


def _check_attempt(session: dict, bundle_id: str, result_digest: str) -> None:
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


def _settled_ids(part: dict, result_id: str) -> set[str]:
    # An incomplete follow-up blocks completion but cannot invalidate an older finding's source.
    original = {item["id"] for item in _result(part, result_id)["settlements"]}
    return original | {entry["id"] for entry in _obligation_view(part)
                       if entry["state"]["kind"] == "settled" and entry["state"]["result_id"] == result_id}


def _obligation_view(part: dict) -> list[dict]:
    """Plan order is authoritative. Later observations never rewrite a result."""
    states = {}
    for definition in _active_version(part)["plan"]["obligations"]:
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


def _triage_view(session: dict, result: dict) -> dict:
    # The result owns the original observation references, even when a later result revises one.
    ids = sorted(f["id"] for f in session["findings"] if f["source"]["result_id"] == result["id"])
    decision = result.get("triage", {})
    if decision.get("kind") == "no_finding":
        if (ids or "finding_ids" in decision or not isinstance(decision.get("basis"), str)
                or not decision["basis"].strip()):
            raise ValueError("Invalid no-finding decision")
        return decision
    return {"kind": "findings", "finding_ids": ids} if ids else {"kind": "untriaged"}


def _export_view(part: dict, export: dict) -> dict:
    """A result consumes exactly its own issued bundle."""
    if export["state"]["kind"] == "issued":
        for result in part["results"]:
            if result["bundle_id"] == export["id"]:
                return {**export, "state": {**export["state"], "kind": "consumed", "result_id": result["id"]}}
    return export


def _stop_view(status: dict) -> dict | None:
    if status["kind"] != "user_stopped":
        return None
    return {"stage": "review", "reason": status["reason"], "at": status["at"]}


def _read_facts(data: dict) -> dict:
    """Remove validated projections before giving records to the writer."""
    for case in data["cases"]:
        if case.get("lifecycle") is not None:
            del case["lifecycle"]["outcome"]
        if _review_sessions(case):
            case.pop("stop", None)
        for session in _review_sessions(case):
            for part in session["slices"]:
                del part["obligations"]
                for export in part["exports"]:
                    if export["state"]["kind"] == "consumed":
                        del export["state"]["result_id"]
                        export["state"]["kind"] = "issued"
                for result in part["results"]:
                    if result["triage"]["kind"] != "no_finding":
                        del result["triage"]
    return data


def _materialize(view: dict) -> dict:
    """Restore v2.2 projections on a detached copy for CLI output and persistence."""
    for part in view["slices"]:
        part["exports"] = [_export_view(part, export) for export in part["exports"]]
        part["obligations"] = _obligation_view(part)
        for result in part["results"]:
            result["triage"] = _triage_view(view, result)
    return view


def _pending(session: dict, *, settling: tuple[str, ...] = ()) -> list[str]:
    pending = []
    for part in session["slices"]:
        if not part["results"]:
            pending.append(f"{part['id']}: independent review")
        pending.extend(item["id"] for item in _obligation_view(part) if item["state"]["kind"] == "pending")
        pending.extend(item["id"] for item in part["results"]
                       if _triage_view(session, item)["kind"] == "untriaged")
    resolved = set(settling)
    for comment in session.get("comments", []):
        if comment["kind"] in {"published", "manual"}:
            resolved.update(comment["finding_ids"])
    pending.extend(item["id"] for item in current_findings(session)
                   if item.get("state", {}).get("kind", "open") in OPEN_FINDING_STATES
                   and item["id"] not in resolved)
    return pending


def _maybe_complete(case: dict[str, Any], *, at: str | None = None) -> bool:
    session = _session(case)
    if session["status"]["kind"] != "reviewing" or _pending(session):
        return False
    session["status"] = {"kind": "completed", "at": at or datetime.now(timezone.utc).isoformat()}
    return True


def _validate_session(session: dict[str, Any], pr_url: str) -> list[str]:
    issues = []
    status = session.get("status", {})
    if status.get("kind") not in {"reviewing", "completed", "user_stopped", "superseded"}:
        issues.append("Invalid session status")
    if status.get("kind") in {"completed", "user_stopped", "superseded"} and not isinstance(status.get("at"), str):
        issues.append("Missing session end time")
    try:
        expected_id = session_id(pr_url, session.get("base"), session.get("head"), session.get("changed_files"))
    except (TypeError, ValueError) as exc:
        return [str(exc)]
    if session.get("id") != expected_id:
        issues.append("Session identity does not match pinned inputs")
    if session.get("schema_version") != SESSION_SCHEMA_VERSION:
        issues.append("Expected session schema 2")
    try:
        if session.get("plan_digest") != digest(_plan_identity(session.get("slices", []))):
            issues.append("Plan digest does not match the active revisions")
    except (KeyError, ValueError):
        issues.append("Invalid slice version")
    if not session.get("slices"):
        issues.append("A session requires at least one slice")
    result_sources = {}
    for slice_ in session.get("slices", []):
        revisions = {item.get("revision") for item in slice_.get("versions", [])}
        if slice_.get("active_revision") not in revisions or len(revisions) != len(slice_.get("versions", [])):
            issues.append(f"{slice_.get('id')}: invalid revision")
        for version in slice_.get("versions", []):
            body = {"revision": version.get("revision"), "plan": version.get("plan")}
            if version.get("id") != digest(body):
                issues.append(f"{slice_.get('id')}: invalid plan version ID")
        consumed = {}
        for export in slice_.get("exports", []):
            kind = (export.get("state") or {}).get("kind")
            if kind not in {"pending_export", "issued", "consumed", "aborted", "superseded", "legacy_unverified"}:
                issues.append(f"{slice_.get('id')}: invalid export state")
            if kind != "consumed" and "result_id" in export["state"]:
                issues.append("Only a consumed export may reference a result")
            if kind == "consumed":
                if export.get("contract_version") != "legacy-v2" and export["slice_revision"] != slice_["active_revision"]:
                    issues.append("Result belongs to an inactive plan")
                consumed[export["id"]] = export["state"]["result_id"]
            if export.get("contract_version") != "legacy-v2":
                if export["session_id"] != session["id"] or export["slice_id"] != slice_["id"]:
                    issues.append("Export belongs to another session or slice")
                identity = {key: value for key, value in export.items() if key not in {"id", "state"}}
                if export.get("id") != digest(identity):
                    issues.append(f"{slice_.get('id')}: invalid export ID")
        if len({item["id"] for item in slice_["exports"]}) != len(slice_["exports"]):
            issues.append("Duplicate export ID")
        for result in slice_["results"]:
            rid = result["id"]
            body = {key: result[key] for key in ("bundle_id", "result_digest", "settlements")}
            if not re.fullmatch(r"[0-9a-f]{64}", result["result_digest"]):
                issues.append("Invalid result digest")
            _check_attempt(session, result["bundle_id"], result["result_digest"])
            if rid != digest(body) or rid in result_sources:
                issues.append("Invalid or duplicate result ID")
            if consumed.pop(result["bundle_id"], None) != rid:
                issues.append("Result lacks its own consumed export")
            result_sources[rid] = (slice_["id"], _settled_ids(slice_, rid))
        if consumed:
            issues.append("Consumed export lacks a result")
        if slice_["obligations"] != _obligation_view(slice_):
            issues.append("Obligations do not match plan and result evidence")
    finding_ids = set()
    for finding in session.get("findings", []):
        finding_ids.add(finding.get("id"))
        source = finding.get("source", {})
        origin, settled = result_sources.get(source.get("result_id"), (None, set()))
        linked = source.get("obligation_ids")
        if origin != source.get("slice_id") or not linked or not set(linked).issubset(settled):
            issues.append(f"Finding {finding.get('id')} has no matching settlement")
        if finding.get("id") != digest(_finding_identity(finding)):
            issues.append(f"Finding {finding.get('id')} has an invalid ID")
        if finding.get("channel") == "technical":
            try:
                evidence = finding.get("evidence")
                if (technical_evidence(evidence, pr_url, session) != evidence
                        or digest(evidence) != finding["report_digest"]):
                    issues.append("Technical evidence changed")
            except ValueError as exc:
                issues.append(str(exc))
        elif finding.get("channel") not in {"public", "private_security"}:
            issues.append(f"Finding {finding.get('id')} has an invalid channel")
        kind = finding.get("state", {}).get("kind")
        if "comments" in session and "state" not in finding and finding["channel"] == "technical":
            kind = "open"
        if kind not in OPEN_FINDING_STATES | TERMINAL_FINDING_STATES:
            issues.append(f"Finding {finding.get('id')} has an invalid state")
        if kind in {"prepared", "approved", "publication_unknown", "published"}:
            state = finding["state"]
            artifact = state.get("artifact") or {}
            identity = {k: v for k, v in artifact.items() if k != "id"}
            try:
                matches = _matches_report(finding, artifact.get("report"), pr_url, session)
            except ValueError:
                matches = False
            if (artifact.get("id") != digest(identity) or artifact.get("finding_id") != finding["id"]
                    or not matches):
                issues.append("Prepared artifact does not match its finding")
            if kind != "prepared":
                approval = state.get("approval") or {}
                event = approval.get("user_event") or {}
                if (approval.get("artifact_id") != artifact.get("id")
                        or event.get("kind") != "explicit_user_instruction"
                        or not str(event.get("reference", "")).strip()):
                    issues.append("Missing approval for the exact artifact")
        if finding.get("channel") == "private_security" and kind in {
            "prepared", "approved", "publication_unknown", "published",
        }:
            issues.append(f"Private finding {finding.get('id')} cannot be published")
    if len(finding_ids) != len(session["findings"]):
        issues.append("Duplicate finding ID")
    for part in session["slices"]:
        for result in part["results"]:
            if result["triage"] != _triage_view(session, result):
                issues.append(f"Invalid findings for result {result['id']}")
    _validate_comments(session, pr_url)
    pending = _pending(session)
    if status.get("kind") == "completed" and pending:
        issues.append("Completed session has pending work")
    if status.get("kind") == "user_stopped" and (
        not isinstance(status.get("reason"), str) or not status["reason"].strip() or not status.get("at")
    ):
        issues.append("Missing stop decision")
    # user_stop checks pending work at the time of the decision. Reconciliation
    # can later resolve the final delivery without resuming a stopped review.
    if status.get("kind") == "user_stopped" and not pending and not any(
        state["kind"] in {"published", "legacy_published"} for _, state in formal_comments(session)
    ):
        issues.append("Stopped session has neither pending work nor a resolved publication")
    return issues


def _delivery(session, fid):
    if fid in superseded_ids(session):
        raise ValueError("Use the current version of this finding.")
    for ids, state in formal_comments(session):
        if fid in ids:
            return state
    return next((c for c in session.get("comments", []) if c["kind"] == "manual" and fid in c["finding_ids"]), None)


def _discard_drafts(session, ids):
    """Changing any member cancels the whole draft, leaving its other findings available."""
    for fid in ids:
        finding = _finding(session, fid)
        if finding.get("state", {}).get("kind") in {"prepared", "approved", "legacy_prepared_unapproved"}:
            finding["state"] = {"kind": "open"}
    if "comments" in session:
        retired = superseded_ids(session)
        session["comments"] = [c for c in session["comments"]
                               if retired_draft(c, retired) or c["kind"] not in {"prepared", "approved"}
                               or set(ids).isdisjoint(c["finding_ids"])]


def replay_receipt(result):
    # The runner already compares typed values with the finding. Keep its actual run evidence.
    return {"digest": digest(result), **{k: v for k, v in result.items() if k not in {"expected", "actual"}}}


def _artifact_id(session, ids, body):
    return digest([session["id"], ids, body])


def comment_reports(session, ids, artifact):
    if "report" in artifact:  # Original approved bytes and replay for a pre-2.3 draft.
        return [(artifact["report"], artifact["replay"])]
    reports = []
    for fid, check in zip(ids, artifact["checks"], strict=True):
        evidence = _finding(session, fid)["evidence"]
        report = {**evidence, "policy": artifact["policy"],
                  "discussion_digest": digest(artifact["snapshot"]),
                  "discussion_check": check["discussion_check"], "why_comment": check["why_comment"],
                  "verification": {**evidence["verification"], "replay": check["recipe"]},
                  "comment": {"draft": artifact["draft"], "snippet": check["snippet"]}}
        reports.append((report, check["receipt"]))
    return reports


def _validate_comments(session, pr_url):
    if "comments" not in session:
        return
    if not isinstance(session["comments"], list):
        raise ValueError("Expected a comment list")
    claimed = set()
    retired = superseded_ids(session)
    manual = {fid for c in session["comments"] if c["kind"] == "manual" for fid in c["finding_ids"]}
    for comment in session["comments"]:
        ids, kind = comment["finding_ids"], comment["kind"]
        if not isinstance(ids, list) or len(set(ids)) != len(ids):
            raise ValueError("Invalid comment references")
        archived = retired_draft(comment, retired)
        if not archived and not retired.isdisjoint(ids):
            raise ValueError("A delivered or pending message cannot refer to a superseded version.")
        for fid in ids:
            finding = _finding(session, fid)
            state = finding.get("state", {})
            if finding["channel"] == "private_security":
                raise ValueError("Private finding in public comment")
            if archived:
                if finding["channel"] != "technical":
                    raise ValueError("Expected technical evidence for a previous draft.")
                continue
            if kind == "manual" and state.get("disposition") in {"kept_private", "handled_by_reviewer"}:
                continue
            if state.get("kind", "open") != "open" or fid in claimed:
                raise ValueError("Conflicting comment references")
            if kind != "manual":
                if fid in manual or finding["channel"] != "technical":
                    raise ValueError("Expected an available technical finding")
                claimed.add(fid)
        if kind == "manual":
            if (comment["session_id"] != session["id"] or ids != sorted(ids)
                    or not comment["author"].strip() or not comment["recorded_at"]
                    or not all(re.fullmatch("[0-9a-f]{64}", comment[k])
                               for k in ("body_digest", "discussion_digest"))
                    or set(comment) != {"kind", "session_id", "finding_ids", "author", "recorded_at",
                                        "url", "body_digest", "discussion_digest"}):
                raise ValueError("Invalid manual delivery")
            continue
        stages = {"prepared": set(), "approved": {"approval"},
                  "publication_unknown": {"approval", "attempt"},
                  "published": {"approval", "attempt", "publication"}}
        if not ids or set(comment) != {"kind", "finding_ids", "artifact"} | stages[kind]:
            raise ValueError("Invalid publication state")
        artifact = comment["artifact"]
        body = {k: v for k, v in artifact.items() if k != "id"}
        if (set(body) != {"checks", "snapshot", "policy", "draft"}
                or artifact["id"] != _artifact_id(session, ids, body)
                or not artifact["draft"].strip()
                or (artifact["snapshot"]["head"], artifact["snapshot"]["base"]) != (session["head"], session["base"])):
            raise ValueError("Changed comment or references")
        for report, receipt in comment_reports(session, ids, artifact):
            # A later policy change can block sending but must not block reconciliation.
            require_policy(report["policy"], public=True)
            if receipt["verified"] is not True or report["pr_url"] != pr_url:
                raise ValueError("Unverified comment")
        if "approval" in comment:
            approval = comment["approval"]
            event = approval["user_event"]
            if (approval["artifact_id"] != artifact["id"] or event["kind"] != "explicit_user_instruction"
                    or not event["reference"].strip()):
                raise ValueError("Missing approval for the exact comment")
        if "attempt" in comment:
            attempt = comment["attempt"]
            if (attempt["artifact_id"] != artifact["id"] or not attempt["author"].strip()
                    or not attempt["started_at"]
                    or attempt["body_digest"] != hashlib.sha256(artifact["draft"].encode()).hexdigest()):
                raise ValueError("Attempt does not match approved comment")
        if "publication" in comment and not comment["publication"]["recorded_at"]:
            raise ValueError("Missing delivery time")


def _validate_manual_comments(case: dict) -> None:
    manual = case.get("manual_comments", [])
    if not isinstance(manual, list):
        raise ValueError("Expected a list of manually posted comments")
    handled = {(s["id"], f["id"]) for s in _review_sessions(case) for f in s["findings"]
               if f.get("state", {}).get("disposition") == "handled_by_reviewer"}
    if len(pending_publications(case)) > 1:
        raise ValueError("Multiple pending deliveries")
    urls = [c["url"].casefold() for c in case.get("legacy_public_comments", [])]
    urls += [c["url"].casefold() for s in _review_sessions(case) for c in s.get("comments", [])
            if c["kind"] == "manual"]
    urls.extend(state["publication"]["url"].casefold() for s in _review_sessions(case)
                for _, state in formal_comments(s) if state["kind"] in {"published", "legacy_published"})
    if any(s.get("comments") for s in _review_sessions(case)) and len(urls) != len(set(urls)):
        raise ValueError("Duplicate delivery")
    if not manual and not handled:
        return
    linked = set()
    urls = {entry["url"].casefold() for entry in public_comments({**case, "manual_comments": []})}
    for entry in manual:
        url = entry["url"]
        session = _session(case, entry["session_id"])
        if (not entry["session_id"] or url.casefold() in urls or not entry["author"].strip()
                or not entry["recorded_at"]
                or not re.fullmatch("[0-9a-f]{64}", entry["body_digest"])
                or not re.fullmatch("[0-9a-f]{64}", entry["discussion_digest"])):
            raise ValueError("Invalid or duplicate manual comment")
        urls.add(url.casefold())
        ids = entry["finding_ids"]
        if not isinstance(ids, list) or ids != sorted(set(ids)):
            raise ValueError("Invalid finding list for manual comment")
        for fid in ids:
            finding = _finding(session, fid)
            if (fid in superseded_ids(session) or finding["channel"] == "private_security"
                    or finding["state"]["kind"] != "disposed"):
                raise ValueError("Comment does not match a reviewer-handled finding")
            linked.add((session["id"], fid))
    if linked != handled:
        raise ValueError("Manual comment links do not match the reviewer-handled findings")


def validate_registry(data: Any, *, reading_history=False) -> list[dict[str, str]]:
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION \
            or data.get("workflow_version") not in {"2.2", "2.3", "2.4", WORKFLOW_VERSION}:
        return [{"field": "schema_version", "message": "Expected registry schema 3 and workflow 2.2 through 2.5"}]
    if type(data.get("generation", 0)) is not int or data.get("generation", 0) < 0:
        return [{"field": "generation", "message": "Expected a nonnegative integer"}]
    cases = data.get("cases")
    if not isinstance(cases, list):
        return [{"field": "cases", "message": "Expected an array"}]
    issues, seen = [], set()
    for index, case in enumerate(cases):
        prefix = f"cases[{index}]"
        try:
            key = normalize_pr_url(case.get("pr_url", ""))
        except (AttributeError, TypeError, ValueError) as exc:
            issues.append({"field": f"{prefix}.pr_url", "message": str(exc)})
            continue
        if key in seen:
            issues.append({"field": f"{prefix}.pr_url", "message": "Duplicate PR"})
        seen.add(key)
        review = case.get("review")
        kind = review.get("kind") if isinstance(review, dict) else None
        if kind not in {"legacy_unknown", "screened_out", "sessions"}:
            issues.append({"field": f"{prefix}.review", "message": "Invalid review type"})
            continue
        if kind == "sessions":
            sessions = review.get("sessions")
            if not isinstance(sessions, list) or not sessions:
                issues.append({"field": f"{prefix}.review.sessions", "message": "Expected a nonempty array"})
                continue
            prior_count = len(issues)
            for session in sessions:
                try:
                    if "comments" in session and data["workflow_version"] == "2.2":
                        raise ValueError("Session comments require workflow 2.3")
                    if data["workflow_version"] in {"2.2", "2.3"} and any(
                            "runtime_evidence" in part for part in session["slices"]):
                        raise ValueError("Runtime evidence requires workflow 2.4")
                    if "finding_revisions" in session and data["workflow_version"] != WORKFLOW_VERSION:
                        raise ValueError("Finding revisions require workflow 2.5")
                    messages = _validate_session(session, key)
                except (KeyError, TypeError, ValueError, AttributeError) as exc:
                    messages = [f"Invalid session record: {exc}"]
                for message in messages:
                    issues.append({"field": f"{prefix}.review.sessions", "message": message})
            if len(issues) != prior_count:
                continue
            try:
                _validate_revisions(sessions)
                expected_stop = _stop_view(_session(case)["status"])
                if case.get("stop") != expected_stop:
                    issues.append({"field": f"{prefix}.stop", "message": "Stop does not match current session"})
            except ValueError as exc:
                issues.append({"field": f"{prefix}.review.current_session_id", "message": str(exc)})
        try:
            _validate_manual_comments(case)
        except (KeyError, AttributeError, TypeError, ValueError) as exc:
            issues.append({"field": f"{prefix}.manual_comments", "message": str(exc)})
            continue
        comments = public_comments(case)
        urls = [item.get("url") for item in comments if isinstance(item, dict)]
        if len(urls) != len(comments) or len(set(urls)) != len(urls):
            issues.append({"field": f"{prefix}.public_comments", "message": "Comment URLs must be unique"})
        for url in urls:
            try:
                fragment = url.split("#", 1)[1]
                if normalize_pr_url(url.split("#", 1)[0]) != key or not re.fullmatch(
                    r"(?:issuecomment-\d+|discussion_r\d+|pullrequestreview-\d+)", fragment
                ):
                    raise ValueError
            except (AttributeError, ValueError, IndexError):
                issues.append({"field": f"{prefix}.public_comments", "message": "Comment URL must belong to this PR"})
        lifecycle = case.get("lifecycle")
        if bool(comments) != (lifecycle is not None):
            issues.append({"field": f"{prefix}.lifecycle", "message": "Only cases with public comments have follow-up records"})
        if lifecycle is not None:
            try:
                follow_up.validate(lifecycle, reading_history=reading_history)
            except ValueError as exc:
                issues.append({"field": f"{prefix}.lifecycle", "message": str(exc)})
        if kind == "screened_out":
            stop = case.get("stop") or {}
            if stop.get("stage") not in {"screen", "dedup"} or not str(stop.get("reason", "")).strip():
                issues.append({"field": f"{prefix}.stop", "message": "Screening requires a reason"})
    return issues


def empty_registry() -> dict:
    return {"schema_version": SCHEMA_VERSION, "workflow_version": WORKFLOW_VERSION,
            "generation": 0, "cases": []}


def load_registry(workspace: Workspace) -> dict:
    data = workspace.read_json(REGISTRY)
    issues = validate_registry(data, reading_history=True)
    if issues:
        raise ValueError("Invalid registry: " + "; ".join(f"{x['field']} {x['message']}" for x in issues))
    return data


class ReviewStore:
    """The only writer for review sessions and their comments."""

    def __init__(self, workspace: Workspace):
        self.workspace = workspace
        self._data = _read_facts(load_registry(workspace))
        self.generation = self._data.get("generation", 0)

    @property
    def data(self) -> dict:
        return {key: ([self._case_view(case) for case in value] if key == "cases" else deepcopy(value))
                for key, value in self._data.items()}

    @staticmethod
    def _case_view(case: dict) -> dict:
        view = deepcopy(case)
        if view.get("lifecycle") is not None:
            view["lifecycle"] = follow_up.project(view["lifecycle"])
        for session in _review_sessions(view):
            _materialize(session)
        if _review_sessions(view):
            stop = _stop_view(_session(view)["status"])
            if stop is not None:
                view["stop"] = stop
        return view

    def case(self, pr_url: str) -> dict | None:
        case = self._case(pr_url)
        return self._case_view(case) if case else None

    def current(self, pr_url: str) -> dict:
        return _materialize(deepcopy(self._current(pr_url)))

    def active(self, pr_url: str) -> dict:
        return _materialize(deepcopy(self._active(pr_url)))

    def active_if_any(self, pr_url: str) -> dict | None:
        case = self._case(pr_url)
        if case and _review_sessions(case) and _session(case)["status"]["kind"] == "reviewing":
            return self.active(pr_url)
        return None

    def _current(self, pr_url: str) -> dict[str, Any]:
        return _session(self._case(pr_url))

    def _active(self, pr_url: str) -> dict[str, Any]:
        session = self._current(pr_url)
        if session["status"]["kind"] != "reviewing":
            raise ValueError("Expected an active review")
        return session

    def refresh_views(self) -> None:
        with self.workspace.locked():
            refresh_views(self.workspace, load_registry(self.workspace))

    def _case(self, pr_url: str, *, create: bool = False) -> dict[str, Any] | None:
        key = normalize_pr_url(pr_url)
        for case in self._data["cases"]:
            if normalize_pr_url(case["pr_url"]) == key:
                return case
        if not create:
            return None
        case = {
            "pr_url": key, "review_number": None, "lifecycle": None,
            "review": {"kind": "sessions", "current_session_id": None, "sessions": []},
        }
        self._data["cases"].append(case)
        return case

    def save(self) -> None:
        output = self.data
        if any("finding_revisions" in s for case in output["cases"] for s in _review_sessions(case)):
            output["workflow_version"] = WORKFLOW_VERSION
        if output["workflow_version"] == "2.2" and any(
                "comments" in s for case in output["cases"] for s in _review_sessions(case)):
            output["workflow_version"] = "2.3"
        issues = validate_registry(output)
        if issues:
            raise ValueError("Invalid update: " + "; ".join(f"{x['field']} {x['message']}" for x in issues))
        with self.workspace.locked():
            current = load_registry(self.workspace)
            if current.get("generation", 0) != self.generation:
                raise ValueError("Concurrent registry update. Reload and try again")
            output["generation"] = self.generation + 1
            output["cases"] = sorted(output["cases"], key=lambda item: (
                item.get("review_number") is None, item.get("review_number") or 0, item["pr_url"]
            ))
            output["updated_at"] = datetime.now(timezone.utc).isoformat()
            check_view_targets(self.workspace)
            self.workspace.replace_generated(REGISTRY, as_json(output))
            self._data, self.generation = _read_facts(deepcopy(output)), output["generation"]
            try:
                refresh_views(self.workspace, output)
            except (OSError, ValueError) as exc:
                raise ValueError("Case saved. Run review_cases.py refresh to repair the views.") from exc

    def screen_out(self, pr_url: str, *, reason: str, stage: str, reviewed_at: str,
                   review_number: int | None = None) -> dict[str, Any]:
        if stage not in {"screen", "dedup"} or not reason.strip():
            raise ValueError("Provide the screening stage and reason")
        case = self._case(pr_url, create=True)
        if case["review"]["kind"] == "legacy_unknown" or _review_sessions(case) or public_comments(case):
            raise ValueError("Cannot screen out an existing review")
        case.update(review_number=review_number or case.get("review_number"),
                    stop={"stage": stage, "reason": reason.strip(), "at": reviewed_at})
        case["review"] = {"kind": "screened_out"}
        self.save()
        return case

    def start(self, pr_url: str, base: str, head: str, changed_files: list[dict[str, Any]],
              plan: dict[str, Any], *, review_number: int | None = None,
              authorization: dict | None = None) -> dict[str, Any]:
        if not (COMMIT.fullmatch(base) and COMMIT.fullmatch(head)):
            raise ValueError("Supply full base and head commit IDs")
        files = _changed_files(changed_files)
        slices = _normalize_plan(plan, files)
        wanted = session_id(pr_url, base, head, files)
        case = self._case(pr_url, create=True)
        if case["review"].get("kind") != "sessions":
            if case["review"].get("kind") != "screened_out" or public_comments(case):
                raise ValueError("Cannot start a session for this case")
            case["review"] = {"kind": "sessions", "current_session_id": None, "sessions": []}
        if pending_publications(case):
            raise ValueError("Reconcile uncertain publication before starting a new session")
        for existing in case["review"]["sessions"]:
            if existing["id"] == wanted:
                if case["review"]["current_session_id"] != wanted:
                    raise ValueError("Cannot reuse a superseded session")
                if existing["plan_digest"] != digest(_plan_identity(slices)):
                    raise ValueError("The same snapshot already has a different plan")
                return _materialize(deepcopy(existing))
        current_id = case["review"].get("current_session_id")
        if current_id:
            previous = _session(case, current_id)
            if previous["status"]["kind"] == "reviewing":
                previous["status"] = {"kind": "superseded", "at": datetime.now(timezone.utc).isoformat()}
        session = {
            "schema_version": SESSION_SCHEMA_VERSION, "id": wanted, "base": base, "head": head,
            "changed_files": files, "slices": slices, "plan_digest": digest(_plan_identity(slices)),
            "findings": [], "status": {"kind": "reviewing"},
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        if authorization is not None:
            session["authorization"] = deepcopy(authorization)
            session["calls"] = []
        case["review"].update(current_session_id=wanted)
        case["review"]["sessions"].append(session)
        case["review_number"] = review_number or case.get("review_number")
        case.pop("stop", None)
        self.save()
        return _materialize(deepcopy(session))

    def renew_authorization(self, pr_url: str, grant: dict) -> dict:
        """Replace approval terms on this revision without resetting the spent count."""
        session = self._active(pr_url)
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
        self.save()
        return {"remaining": grant["max_calls"] - len(session["calls"])}

    def value_context(self, pr_url: str) -> dict:
        session = self._active(pr_url)
        evidence = {"calls": session.get("calls", []), "plan": session["plan_digest"],
                    "results": [part.get("results", []) for part in session["slices"]]}
        return {"calls_seen": len(evidence["calls"]), "answers": digest(evidence)}

    def assess_value(self, pr_url: str, record: dict, snapshot: str) -> dict:
        session = self._active(pr_url)
        context = self.value_context(pr_url)
        if record.get("snapshot") != snapshot or any(record.get(k) != v for k, v in context.items()):
            raise ValueError("Review value must reference the discussion and answers actually assessed.")
        session["review_value"] = deepcopy(record)
        self.save()
        return deepcopy(session["review_value"])

    def reserve_call(self, pr_url: str, slice_id: str, bundle_id: str, settings: dict,
                     *, timeout_seconds: int | None = None, value_snapshot: str | None = None) -> tuple[dict, bytes]:
        """Commit one attempt and return the exact checked bytes, never a path to reread."""
        session = self._active(pr_url)
        grant = session.get("authorization")
        if not grant or grant["arc9"] != settings:
            raise ValueError("Missing authorization or changed arc9 settings. Ask again.")
        if len(session["calls"]) >= grant["max_calls"]:
            raise ValueError("Authorized arc9 call limit reached.")
        current = _slice(session, slice_id)
        export = next((i for i in current["exports"] if i["id"] == bundle_id), None)
        if not export or _export_view(current, export)["state"]["kind"] != "issued":
            raise ValueError("An issued bundle is required.")
        import review_value
        value = session.get("review_value", {})
        review_value.require(value, pr_url, session["base"], session["head"])
        if (not value_snapshot or value.get("snapshot") != value_snapshot
                or any(value.get(k) != v for k, v in self.value_context(pr_url).items())):
            raise ValueError("Reassess review value after changed discussion or a previous arc9 attempt.")
        path = self.workspace.material(export["output"])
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
            if self.workspace.material(item["response_path"]).exists():
                raise ValueError("An answer already occupies this attempt's response path.")
        elif any(c["bundle_id"] == bundle_id and "response_path" in c for c in session["calls"]):
            raise ValueError("Keep using the managed arc9 handoff for this bundle.")
        session["calls"].append(item)
        self.save()
        receipt = {**item, "input": export["output"], "remaining": grant["max_calls"] - item["index"]}
        return receipt, payload

    def record_answer(self, pr_url: str, receipt: dict, result: dict) -> None:
        """Bind the checked response to its reservation before allowing settlements."""
        session = self._active(pr_url)
        index = receipt["index"] - 1
        if not 0 <= index < len(session["calls"]):
            raise ValueError("This attempt does not belong to the active session.")
        call = session["calls"][index]
        if ("response_path" not in call or "result_digest" in call
                or any(receipt.get(k) != v for k, v in call.items())):
            raise ValueError("The reserved attempt changed before arc9 returned.")
        self.workspace.create_json(self.workspace.material(call["response_path"]), result)
        call["result_digest"] = digest(result)
        self.save()

    def reserve_export(self, pr_url: str, slice_id: str, materials: dict[str, Any], output: Path,
                       *, max_bytes: int = 500_000) -> dict[str, Any]:
        session, output = self._active(pr_url), self.workspace.material(output)
        slice_ = _slice(session, slice_id)
        if len(material_bytes(materials)) > max_bytes:
            raise ValueError("Slice too large. Replan without truncating")
        base = {
            "session_id": session["id"], "slice_id": slice_id,
            "slice_revision": slice_["active_revision"], "payload_digest": digest(materials),
            "materials_sha256": materials_sha256(materials), "contract_version": CONTRACT_VERSION,
            "output": output.relative_to(self.workspace.root).as_posix(),
        }
        compatible = [item for item in slice_["exports"] if all(item.get(key) == value for key, value in base.items())]
        for export in reversed(compatible):
            if export["state"]["kind"] in {"pending_export", "issued"}:
                return deepcopy(_export_view(slice_, export))
        attempt = max((item.get("attempt", 0) for item in compatible), default=0) + 1
        identity = {**base, "attempt": attempt}
        export = {"id": digest(identity), **identity, "state": {"kind": "pending_export"}}
        slice_["exports"].append(export)
        self.save()
        return export

    def finalize_export(self, pr_url: str, slice_id: str, bundle_id: str, output: Path) -> dict[str, Any]:
        session = self._active(pr_url)
        slice_ = _slice(session, slice_id)
        export = next((item for item in slice_["exports"] if item["id"] == bundle_id), None)
        if export is not None:
            view = _export_view(slice_, export)
            if view["state"]["kind"] == "consumed":
                return deepcopy(view)
        if export is None or export["state"]["kind"] not in {"pending_export", "issued"}:
            raise ValueError("Expected a pending export")
        output = self.workspace.material(output)
        if output != self.workspace.material(export["output"]) or not output.is_file():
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
                    and _export_view(slice_, previous)["state"]["kind"] == "issued"):
                previous["state"] = {"kind": "superseded", "replacement_id": export["id"]}
        self.save()
        return export

    def abort_export(self, pr_url: str, slice_id: str, bundle_id: str, reason: str) -> dict[str, Any]:
        session = self._active(pr_url)
        export = next((item for item in _slice(session, slice_id)["exports"] if item["id"] == bundle_id), None)
        if export is None or export["state"]["kind"] != "pending_export":
            raise ValueError("Only pending exports can be aborted")
        export["state"] = {"kind": "aborted", "reason": reason.strip() or "export failed"}
        self.save()
        return export

    def revise_plan(self, pr_url: str, plan: dict[str, Any]) -> dict[str, Any]:
        session = self._active(pr_url)
        replacement = _normalize_plan(plan, session["changed_files"])
        current_by_id = {x["id"]: x for x in session["slices"]}
        replacement_by_id = {x["id"]: x for x in replacement}
        if set(current_by_id) != set(replacement_by_id):
            raise ValueError("Keep slice IDs unchanged when revising")
        changed = []
        for slice_id, current in current_by_id.items():
            incoming_plan = _active_version(replacement_by_id[slice_id])["plan"]
            if _active_version(current)["plan"] == incoming_plan:
                continue
            live_exports = [item for item in current["exports"] if item["slice_revision"] == current["active_revision"]
                            and item["state"]["kind"] != "aborted"]
            if live_exports or current["results"]:
                raise ValueError(f"Slice {slice_id} has issued materials")
            revision = current["active_revision"] + 1
            version = {"revision": revision, "plan": deepcopy(incoming_plan)}
            version["id"] = digest(version)
            current["versions"].append(version)
            current["active_revision"] = revision
            changed.append({"slice_id": slice_id, "revision": revision})
        if changed:
            session["plan_digest"] = digest(_plan_identity(session["slices"]))
            self.save()
        return {"session_id": session["id"], "changed": changed}

    def ingest(self, pr_url: str, slice_id: str, bundle_id: str, result: dict[str, Any],
               settlements: list[dict[str, str]]) -> dict[str, Any]:
        session = self._active(pr_url)
        slice_ = _slice(session, slice_id)
        export = next((item for item in slice_["exports"] if item["id"] == bundle_id), None)
        if export is None or export["state"]["kind"] != "issued":
            raise ValueError("No issued bundle for this session and slice")
        result_digest = digest(result)
        _check_attempt(session, bundle_id, result_digest)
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
            return deepcopy({**existing, "triage": _triage_view(session, existing)})
        if _export_view(slice_, export)["state"]["kind"] == "consumed":
            raise ValueError("A different result already consumed this bundle")
        record = {"id": record_id, **body}
        updated = [*slice_["results"], record]
        # Validate the proposed set before changing the live session.
        _obligation_view({**slice_, "results": updated})
        slice_["results"] = updated
        self.save()
        return {**record, "triage": _triage_view(session, record)}

    def supplement(self, pr_url: str, slice_id: str, result_id: str, report: str) -> dict:
        session = self._current(pr_url)
        part = _slice(session, slice_id)
        _result(part, result_id)
        path = self.workspace.material(report)
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8-sig"))
        if (not isinstance(data, dict) or set(data) != {"base", "head", "result_id", "observations"}
                or data["result_id"] != result_id
                or any(data[k] != session[k] for k in ("base", "head"))):
            raise ValueError("Expected the pinned base, head, accepted result_id and observations")
        body = {"result_id": data["result_id"], "report": path.relative_to(self.workspace.root).as_posix(),
                "sha256": hashlib.sha256(raw).hexdigest(), "observations": data["observations"]}
        event_id = digest(body)
        events = part.get("runtime_evidence", [])
        for prior in events:
            if prior["id"] == event_id:
                return deepcopy(prior)
            if prior["report"] == body["report"]:
                raise ValueError("Preserve the original runtime report. Use a new path for new evidence.")
        self._active(pr_url)
        event = {**body, "id": event_id, "at": datetime.now(timezone.utc).isoformat()}
        updated = [*events, event]
        _obligation_view({**part, "runtime_evidence": updated})
        part["runtime_evidence"] = updated
        if self._data["workflow_version"] in {"2.2", "2.3"}:
            self._data["workflow_version"] = "2.4"
        self.save()
        return deepcopy(event)

    def triage_no_finding(self, pr_url: str, slice_id: str, result_id: str, *, basis: str,
                          referred: bool = False) -> dict[str, Any]:
        case, session = self._case(pr_url), self._active(pr_url)
        result = _result(_slice(session, slice_id), result_id)
        if _triage_view(session, result)["kind"] != "untriaged":
            raise ValueError("Result already triaged")
        if not basis.strip():
            raise ValueError("Explain why the result has no finding")
        result["triage"] = {"kind": "no_finding", "basis": basis.strip()}
        if referred:
            result["triage"]["reason"] = "official_channel"
        _maybe_complete(case)
        self.save()
        return result

    def add_finding(self, pr_url: str, slice_id: str, result_id: str, obligation_ids: list[str],
                    *, report: dict[str, Any], channel: str, revises=None, previous_session=None,
                    distinct=False, basis=None) -> dict[str, Any]:
        if channel not in {"technical", "public"}:
            raise ValueError("Stop and consult the official private reporting channel.")
        session = self._active(pr_url)
        if channel == "technical":
            report = technical_evidence(report, normalize_pr_url(pr_url), session)
        result = _result(_slice(session, slice_id), result_id)
        settled = _settled_ids(_slice(session, slice_id), result_id)
        if not obligation_ids or not set(obligation_ids).issubset(settled):
            raise ValueError("Obligations do not belong to this result")
        if "triage" in result:
            raise ValueError("Result already marked as no finding")
        identity = {
            "source": {"slice_id": slice_id, "result_id": result_id,
                       "obligation_ids": sorted(set(obligation_ids))},
            "report_digest": digest(report), "channel": channel,
        }
        finding = {"id": digest(identity), **identity, "state": {"kind": "open"}}
        if channel == "technical":
            finding["evidence"] = deepcopy(report)
        existing = next((item for item in session["findings"] if item["id"] == finding["id"]), None)
        if previous_session is not None and (not previous_session or revises is None):
            raise ValueError("Use --previous-session with --revises.")
        previous_session = previous_session or session["id"]
        if revises is not None and distinct:
            raise ValueError("Choose either a new finding or a revision.")
        if revises is not None or distinct:
            if channel != "technical" or not isinstance(basis, str) or not basis.strip():
                raise ValueError("Provide a basis for the new finding or revision.")
            basis = basis.strip()
        elif basis is not None:
            raise ValueError("Use --basis with --distinct or --revises.")
        if existing is not None:
            if existing["id"] in superseded_ids(session):
                raise ValueError("Use the current version of this finding.")
            if revises is not None and not any(
                    link["previous_session"] == previous_session and link["previous"] == revises
                    and link["current"] == existing["id"] and link["basis"] == basis
                    for link in session.get("finding_revisions", [])):
                raise ValueError("This observation already belongs to a finding.")
            if distinct and existing.get("distinct_basis") != basis:
                raise ValueError("This observation already belongs to a finding.")
            return deepcopy(existing)
        if channel == "public" and "authorization" in session:
            raise ValueError("Record a technical observation before drafting a new comment.")
        if channel == "technical":
            if revises is not None:
                case = self._case(pr_url)
                if pending_publications(case):
                    raise ValueError("Reconcile the pending publication before revising.")
                if previous_session == session["id"]:
                    delivery = _delivery(session, revises)
                    if delivery and delivery["kind"] not in {"prepared", "approved"}:
                        raise ValueError("Cannot revise a delivered finding in place.")
                candidate = dict(session, findings=[*session["findings"], finding])
                session["finding_revisions"] = _with_revision(
                    case, candidate, previous_session, revises, finding["id"], basis)
            elif distinct:
                finding["distinct_basis"] = basis
            elif any(f["channel"] == "technical" for s in _review_sessions(self._case(pr_url)) for f in s["findings"]):
                raise ValueError("Inspect status. Use --revises ID or --distinct with --basis for this PR.")
            finding["recorded_at"] = datetime.now(timezone.utc).isoformat()
            session.setdefault("comments", [])
            del finding["state"]
        session["findings"].append(finding)
        self.save()
        return deepcopy(finding)

    def link_revision(self, pr_url, session_id, previous, current, basis, previous_session=None):
        """Classify two existing records without rewriting either or reopening the review."""
        case = self._case(pr_url)
        session = _session(case, session_id)
        if not session_id or session["status"]["kind"] != "completed" or pending_publications(case):
            raise ValueError("Select a completed session with no pending delivery.")
        if not isinstance(basis, str) or not basis.strip() or previous_session == "":
            raise ValueError("Supply the original session and explain the revision.")
        previous_session = previous_session or session_id
        for link in session.get("finding_revisions", []):
            if (link["previous_session"] == previous_session and link["previous"] == previous
                    and link["current"] == current and link["basis"] == basis.strip()):
                return deepcopy(link)
        if previous_session == session_id:
            old = _finding(session, previous)
            if (old.get("state", {}).get("disposition") not in {"withdrawn", "kept_private"}
                    or _delivery(session, previous)):
                raise ValueError("Only a private or withdrawn predecessor can be linked retrospectively.")
        session["finding_revisions"] = _with_revision(case, session, previous_session, previous, current, basis)
        self.save()
        return deepcopy(session["finding_revisions"][-1])

    def check_preparation(self, pr_url: str, finding_id: str, report: dict) -> dict:
        return deepcopy(self._check_preparation(pr_url, finding_id, report))

    def check_briefs(self, pr_url, reports):
        """Check before replay and derive the references again at the point of storage."""
        import feedback
        session = self._active(pr_url)
        refs = []
        for report in reports:
            plan = feedback.brief(self.workspace, report, "pr", session=session)
            if plan["brief"] != reports[0]["brief"]:
                raise ValueError("All findings must address the same reader and decision.")
            refs.append(plan["brief_id"])
        return refs

    def _check_preparation(self, pr_url: str, finding_id: str, report: dict) -> dict:
        """Reject an unrelated finding before replay and again when committing the draft."""
        session = self._active(pr_url)
        finding = _finding(session, finding_id)
        if finding["channel"] not in {"technical", "public"}:
            raise ValueError("Private findings cannot be prepared for publication")
        decision = _delivery(session, finding_id) or finding.get("state", {})
        if decision.get("kind") in {"manual", "publication_unknown", "legacy_publication_unknown",
                                    "published", "legacy_published", "disposed"}:
            raise ValueError("Finding cannot be prepared again")
        if finding["channel"] == "technical":
            require_public_policy(session, report)
        if not _matches_report(finding, report, normalize_pr_url(pr_url), session):
            raise ValueError("Report does not match the finding")
        return finding

    def prepare(self, pr_url: str, finding_id: str, *, report: dict[str, Any], draft: str,
                snapshot: dict[str, Any], replay: dict[str, Any]) -> dict[str, Any]:
        finding = self._check_preparation(pr_url, finding_id, report)
        if not draft.strip() or (finding["channel"] == "technical" and report["comment"]["draft"] != draft):
            raise ValueError("Draft does not match the report")
        if finding["channel"] == "technical":
            return self.prepare_comment(pr_url, [finding_id], [report], [replay], snapshot)
        # Pre-2.3 records already pin the whole report. Keep their original approval format.
        body = {"finding_id": finding_id, "report": report, "draft": draft,
                "snapshot": snapshot, "replay": replay}
        artifact = {"id": digest(body), **body}
        finding["state"] = {"kind": "prepared", "artifact": artifact}
        self.save()
        return artifact

    def prepare_comment(self, pr_url, ids, reports, replays, snapshot):
        session = self._active(pr_url)
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Select distinct findings")
        briefs = self.check_briefs(pr_url, reports)
        draft, policy = reports[0]["comment"]["draft"], reports[0]["policy"]
        checks = []
        for fid, report, replay, brief_id in zip(ids, reports, replays, briefs, strict=True):
            finding = self._check_preparation(pr_url, fid, report)
            if (finding["channel"] != "technical" or report["comment"]["draft"] != draft
                    or report["policy"] != policy or report["discussion_digest"] != digest(snapshot)):
                raise ValueError("All findings must share the draft, policy and discussion")
            checks.append({"discussion_check": report["discussion_check"], "why_comment": report["why_comment"],
                           "brief_id": brief_id,
                           "snippet": report["comment"]["snippet"], "recipe": report["verification"]["replay"],
                           "receipt": replay_receipt(replay)})
        body = {"draft": draft, "snapshot": snapshot, "policy": policy, "checks": checks}
        artifact = {"id": _artifact_id(session, ids, body), **body}
        _discard_drafts(session, ids)
        session.setdefault("comments", []).append({"kind": "prepared", "finding_ids": ids, "artifact": artifact})
        self.save()
        return artifact

    def approve_prepared(self, pr_url: str, finding_id: str, prepared_id: str,
                         *, user_event: dict[str, str]) -> dict[str, Any]:
        state = _delivery(self._active(pr_url), finding_id)
        if not state or state["kind"] != "prepared" or state["artifact"]["id"] != prepared_id:
            raise ValueError("Only the currently displayed draft can be approved")
        disclosure.check_artifact(state["artifact"])
        if not isinstance(user_event.get("reference"), str) or user_event.get("kind") != "explicit_user_instruction" or not user_event["reference"].strip():
            raise ValueError("Approval requires an explicit user instruction")
        for prior in self._active(pr_url).get("undelivered", []):
            approval = prior["delivery"].get("approval", {})
            if approval.get("user_event", {}).get("reference", "").strip() == user_event["reference"].strip():
                raise ValueError("Obtain fresh approval after non-delivery")
        approval = {"artifact_id": prepared_id, "user_event": deepcopy(user_event),
                    "recorded_at": datetime.now(timezone.utc).isoformat()}
        state.update(kind="approved", approval=approval)
        self.save()
        return approval

    def approved_artifact(self, pr_url: str, finding_id: str) -> dict[str, Any]:
        return deepcopy(self._approved(pr_url, finding_id)["artifact"])

    def _approved(self, pr_url, finding_id):
        state = _delivery(self._active(pr_url), finding_id)
        if not state or state["kind"] != "approved":
            raise ValueError("Missing explicit approval")
        return state

    def approved_reports(self, pr_url, finding_id):
        state = self._approved(pr_url, finding_id)
        return deepcopy(comment_reports(self._active(pr_url), state.get("finding_ids", [finding_id]),
                                        state["artifact"]))

    def begin_publish(self, pr_url: str, finding_id: str, *, snapshot: dict[str, Any], author: str) -> dict[str, Any]:
        if pending_publications(self._case(pr_url)):
            raise ValueError("Reconcile the pending publication first")
        state = self._approved(pr_url, finding_id)
        disclosure.check_artifact(state["artifact"])
        session = self._active(pr_url)
        if _finding(session, finding_id)["channel"] == "technical":
            for report, _ in self.approved_reports(pr_url, finding_id):
                require_public_policy(session, report)
        if digest(snapshot) != digest(state["artifact"]["snapshot"]):
            raise ValueError("PR changed. Prepare and approve again")
        if not isinstance(author, str) or not author.strip():
            raise ValueError("Missing GitHub login")
        from delivery import attempt as delivery_attempt
        attempt = delivery_attempt(state["artifact"]["id"], author, state["artifact"]["draft"])
        state.update(kind="publication_unknown", attempt=attempt)
        self.save()
        return deepcopy(attempt)

    def pending_publication(self, pr_url: str):
        return deepcopy(self._pending_publication(pr_url))

    def _pending_publication(self, pr_url: str):
        found = pending_publications(self._case(pr_url))
        if len(found) != 1:
            raise ValueError("Expected a single pending publication")
        return found[0]

    def confirm_not_sent(self, pr_url, finding_id, decision):
        session, ids, state = self._pending_publication(pr_url)
        if finding_id not in ids or not decision.get("not_sent") or not decision.get("evidence"):
            raise ValueError("Missing non-delivery evidence")
        session.setdefault("undelivered", []).append(dict(
            finding_ids=ids, delivery=deepcopy(state), resolution=deepcopy(decision),
            recorded_at=datetime.now(timezone.utc).isoformat()))
        if "finding_ids" in state:
            session["comments"].remove(state)
        else:
            _finding(session, finding_id)["state"] = {"kind": "open"}
        self.save()

    def confirm_publish(self, pr_url: str, finding_id: str, comment_url: str,
                        *, recorded_at: str | None = None) -> dict[str, Any]:
        case = self._case(pr_url)
        session, ids, state = self._pending_publication(pr_url)
        if finding_id not in ids:
            raise ValueError("No matching publication attempt")
        prefix = normalize_pr_url(pr_url) + "#issuecomment-"
        if not comment_url.startswith(prefix) or not comment_url[len(prefix):].isdigit():
            raise ValueError("Comment URL belongs to another PR")
        publication = {"url": comment_url, "recorded_at": recorded_at or datetime.now(timezone.utc).isoformat()}
        if state["kind"] == "legacy_publication_unknown":
            state.update(kind="legacy_published", publication=publication, legacy_attempt=state.pop("attempt"))
        else:
            state.update(kind="published", publication=publication)
        case["lifecycle"] = follow_up.after_comment(case.get("lifecycle"))
        if session["id"] == case["review"].get("current_session_id"):
            _maybe_complete(case)
        self.save()
        return publication

    def record_manual_comment(self, pr_url: str, url: str, *, author: str, body_digest: str,
                              discussion_digest: str, finding_ids: list[str], close: bool) -> dict:
        """Link a verified external post and settle only the selected findings in one save."""
        case = self._case(pr_url)
        session = self._current(pr_url)
        if session["status"]["kind"] not in {"reviewing", "completed"}:
            raise ValueError("Expected an active or completed review")
        if pending_publications(case):
            raise ValueError("Reconcile the pending publication first")
        ids = sorted(set(finding_ids))
        existing = next((c for c in public_comments(case) if c["url"].casefold() == url.casefold()), None)
        if existing:
            if ((existing.get("kind") != "manual" and existing not in case.get("manual_comments", []))
                    or existing["body_digest"] != body_digest
                    or existing["author"] != author or existing["session_id"] != session["id"]
                    or existing["finding_ids"] != ids):
                raise ValueError("Comment already recorded with different evidence or delivery")
            if close and case["lifecycle"]["next_action"] != "none":
                if session["status"]["kind"] != "completed":
                    raise ValueError("Finish remaining review work before archiving")
                self.update_lifecycle(pr_url, next_action="none")
            return deepcopy(existing)

        now = datetime.now(timezone.utc).isoformat()
        selected = [_finding(session, fid) for fid in ids]
        for finding in selected:
            state = _delivery(session, finding["id"]) or finding.get("state", {"kind": "open"})
            if (finding["channel"] == "private_security" or
                    (state["kind"] not in {"open", "prepared", "approved", "legacy_prepared_unapproved", "manual"}
                     and state.get("disposition") not in {"kept_private", "handled_by_reviewer"})):
                raise ValueError("Cannot link this finding to a manual comment")
        if (close or not ids) and _pending(session, settling=tuple(ids)):
            raise ValueError("Finish remaining review work before archiving or recording an unlinked comment")
        if private_referral_only(self._case_view(case)):
            raise ValueError("Cannot record a public comment on a private referral")

        _discard_drafts(session, ids)
        record = {"kind": "manual", "url": url, "author": author, "recorded_at": now, "body_digest": body_digest,
                  "discussion_digest": discussion_digest, "session_id": session["id"], "finding_ids": ids}
        session.setdefault("comments", []).append(record)
        _maybe_complete(case, at=now)
        case["lifecycle"] = follow_up.after_comment(case.get("lifecycle"), close=close)
        self.save()
        return record

    def dispose(self, pr_url: str, finding_id: str, disposition: str) -> dict[str, Any]:
        if disposition not in {"withdrawn", "fixed_before_publication", "kept_private"}:
            raise ValueError("Invalid disposition")
        case, finding = self._case(pr_url), _finding(self._active(pr_url), finding_id)
        session = self._active(pr_url)
        state = _delivery(session, finding_id) or finding.get("state", {"kind": "open"})
        if state["kind"] not in {"open", "prepared", "approved", "legacy_prepared_unapproved"}:
            raise ValueError("Finding cannot be disposed")
        _discard_drafts(session, [finding_id])
        finding["state"] = {"kind": "disposed", "disposition": disposition,
                            "at": datetime.now(timezone.utc).isoformat()}
        _maybe_complete(case)
        self.save()
        return finding

    def complete(self, pr_url: str) -> dict[str, Any]:
        case, session = self._case(pr_url), self._current(pr_url)
        if session["status"]["kind"] == "completed":
            return _materialize(deepcopy(session))
        if not _maybe_complete(case):
            raise ValueError("Unfinished review: " + ", ".join(_pending(session)))
        self.save()
        return _materialize(deepcopy(session))

    def resume(self, pr_url, expected_id, base, head, changed_files):
        """Reopen only the stopped session explicitly selected by the reviewer."""
        case = self._case(pr_url)
        session = _session(case)
        stop = session["status"]
        if session["id"] != expected_id or stop["kind"] != "user_stopped":
            raise ValueError("Select the current user-stopped session from status.")
        if session_id(pr_url, base, head, changed_files) != expected_id:
            raise ValueError("PR snapshot changed. Reassess the new revision separately.")
        if pending_publications(case):
            raise ValueError("Reconcile uncertain publication before resuming.")
        if not _pending(session):
            raise ValueError("No pending review work to resume.")
        session.setdefault("resumptions", []).append({
            "stop": stop, "resumed_at": datetime.now(timezone.utc).isoformat(),
        })
        session["status"] = {"kind": "reviewing"}
        self.save()
        return {"session_id": expected_id, "status": session["status"]["kind"],
                "findings": len(current_findings(session)), "calls_used": len(session.get("calls", []))}

    def user_stop(self, pr_url: str, *, reason: str) -> dict[str, Any]:
        session = self._active(pr_url)
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Explain why the review stopped")
        if not _pending(session):
            raise ValueError("No pending work. Complete the session")
        session["status"] = {"kind": "user_stopped", "at": datetime.now(timezone.utc).isoformat(),
                             "reason": reason.strip()}
        self.save()
        return _materialize(deepcopy(session))

    def update_lifecycle(self, pr_url: str, **changes: str) -> dict[str, Any]:
        case = self._case(pr_url)
        if case is None or not public_comments(case):
            raise ValueError("No case with a public comment")
        lifecycle = follow_up.change(case["lifecycle"], changes)
        if follow_up.tracking(lifecycle) == "archived" and _review_sessions(case):
            if pending_publications(case):
                raise ValueError("Reconcile the pending publication before archiving")
            if self._current(pr_url)["status"]["kind"] == "reviewing":
                raise ValueError("Finish remaining review work before archiving")
        case["lifecycle"] = lifecycle
        self.save()
        return follow_up.project(lifecycle)
