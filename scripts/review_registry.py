"""Read and validate the private registry and reconstruct its derived session fields."""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

import follow_up
from case_views import _review_sessions, _session, formal_comments, public_comments
from finding_evidence import technical_evidence
from review_comments import validate_comments, validate_manual_comments
from review_findings import finding_identity, matches_report, validate_revisions
from review_identity import digest, normalize_pr_url, session_id
from review_plan import plan_identity
from review_progress import (
    OPEN_FINDING_STATES,
    TERMINAL_FINDING_STATES,
    check_attempt,
    materialize,
    obligation_view,
    pending_work,
    settled_ids,
    stop_view,
    triage_view,
)
from workspace import REGISTRY, Workspace


SCHEMA_VERSION = 3
WORKFLOW_VERSION = "2.5"
SESSION_SCHEMA_VERSION = 2


def read_facts(data: dict) -> dict:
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
        if session.get("plan_digest") != digest(plan_identity(session.get("slices", []))):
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
            check_attempt(session, result["bundle_id"], result["result_digest"])
            if rid != digest(body) or rid in result_sources:
                issues.append("Invalid or duplicate result ID")
            if consumed.pop(result["bundle_id"], None) != rid:
                issues.append("Result lacks its own consumed export")
            result_sources[rid] = (slice_["id"], settled_ids(slice_, rid))
        if consumed:
            issues.append("Consumed export lacks a result")
        if slice_["obligations"] != obligation_view(slice_):
            issues.append("Obligations do not match plan and result evidence")
    finding_ids = set()
    for finding in session.get("findings", []):
        finding_ids.add(finding.get("id"))
        source = finding.get("source", {})
        origin, settled = result_sources.get(source.get("result_id"), (None, set()))
        linked = source.get("obligation_ids")
        if origin != source.get("slice_id") or not linked or not set(linked).issubset(settled):
            issues.append(f"Finding {finding.get('id')} has no matching settlement")
        if finding.get("id") != digest(finding_identity(finding)):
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
                matches = matches_report(finding, artifact.get("report"), pr_url, session)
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
            if result["triage"] != triage_view(session, result):
                issues.append(f"Invalid findings for result {result['id']}")
    validate_comments(session, pr_url)
    pending = pending_work(session)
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
                validate_revisions(sessions)
                expected_stop = stop_view(_session(case)["status"])
                if case.get("stop") != expected_stop:
                    issues.append({"field": f"{prefix}.stop", "message": "Stop does not match current session"})
            except ValueError as exc:
                issues.append({"field": f"{prefix}.review.current_session_id", "message": str(exc)})
        try:
            validate_manual_comments(case)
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


def case_view(case: dict) -> dict:
    view = deepcopy(case)
    if view.get("lifecycle") is not None:
        view["lifecycle"] = follow_up.project(view["lifecycle"])
    for session in _review_sessions(view):
        materialize(session)
    if _review_sessions(view):
        stop = stop_view(_session(view)["status"])
        if stop is not None:
            view["stop"] = stop
    return view


def find_case(cases, key):
    return next((c for c in cases if normalize_pr_url(c["pr_url"]) == key), None)


def reviewing_session(case, *, optional=False):
    if optional and (not case or not _review_sessions(case)):
        return None
    session = _session(case)
    if session["status"]["kind"] != "reviewing":
        if optional:
            return None
        raise ValueError("Expected an active review")
    return session


def session_snapshot(session):
    """Reconstruct all derived fields without sharing mutable state with the caller."""
    return materialize(deepcopy(session))


def active_session(workspace, pr_url, *, optional=False):
    """Read one independent session snapshot without constructing a writer."""
    key = normalize_pr_url(pr_url)
    case = find_case(read_facts(load_registry(workspace))["cases"], key)
    session = reviewing_session(case, optional=optional)
    return session_snapshot(session) if session is not None else None
