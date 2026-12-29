"""Validate finding identity and lineage. Changes apply only to the supplied review."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from case_views import _review_sessions, _session, finding_delivery, get_finding, pending_publications, superseded_ids
from finding_evidence import required_text, technical_evidence
from review_identity import digest, normalize_pr_url
from review_plan import get_slice
from review_progress import get_result, settled_ids


def finding_identity(finding: dict[str, Any]) -> dict[str, Any]:
    return {"source": finding["source"], "report_digest": finding["report_digest"], "channel": finding["channel"]}


def validate_revisions(sessions):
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
    validate_revisions([candidate if s["id"] == session["id"] else s for s in _review_sessions(case)])
    return links


def matches_report(finding: dict, report: dict, url: str, session: dict) -> bool:
    # Pre-existing public records pinned the full report, including the draft.
    if finding["channel"] == "technical":
        report = technical_evidence(report, url, session)
    return digest(report) == finding["report_digest"]


def add_finding(case, session, pr_url, slice_id: str, result_id: str, obligation_ids: list[str],
                *, report: dict[str, Any], channel: str, revises=None, previous_session=None,
                distinct=False, basis=None) -> tuple[dict, bool]:
    if channel not in {"technical", "public"}:
        raise ValueError("Stop and consult the official private reporting channel.")
    if channel == "technical":
        report = technical_evidence(report, normalize_pr_url(pr_url), session)
    result = get_result(get_slice(session, slice_id), result_id)
    settled = settled_ids(get_slice(session, slice_id), result_id)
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
        return deepcopy(existing), False
    if channel == "public" and "authorization" in session:
        raise ValueError("Record a technical observation before drafting a new comment.")
    if channel == "technical":
        if revises is not None:
            if pending_publications(case):
                raise ValueError("Reconcile the pending publication before revising.")
            if previous_session == session["id"]:
                delivery = finding_delivery(session, revises)
                if delivery and delivery["kind"] not in {"prepared", "approved"}:
                    raise ValueError("Cannot revise a delivered finding in place.")
            candidate = dict(session, findings=[*session["findings"], finding])
            session["finding_revisions"] = _with_revision(
                case, candidate, previous_session, revises, finding["id"], basis)
        elif distinct:
            finding["distinct_basis"] = basis
        elif any(f["channel"] == "technical" for s in _review_sessions(case) for f in s["findings"]):
            raise ValueError("Inspect status. Use --revises ID or --distinct with --basis for this PR.")
        finding["recorded_at"] = datetime.now(timezone.utc).isoformat()
        session.setdefault("comments", [])
        del finding["state"]
    session["findings"].append(finding)
    return deepcopy(finding), True


def link_revision(case, session_id, previous, current, basis, previous_session=None):
    """Classify two existing records without rewriting either or reopening the review."""
    session = _session(case, session_id)
    if not session_id or session["status"]["kind"] != "completed" or pending_publications(case):
        raise ValueError("Select a completed session with no pending delivery.")
    if not isinstance(basis, str) or not basis.strip() or previous_session == "":
        raise ValueError("Supply the original session and explain the revision.")
    previous_session = previous_session or session_id
    for link in session.get("finding_revisions", []):
        if (link["previous_session"] == previous_session and link["previous"] == previous
                and link["current"] == current and link["basis"] == basis.strip()):
            return deepcopy(link), False
    if previous_session == session_id:
        old = get_finding(session, previous)
        if (old.get("state", {}).get("disposition") not in {"withdrawn", "kept_private"}
                or finding_delivery(session, previous)):
            raise ValueError("Only a private or withdrawn predecessor can be linked retrospectively.")
    session["finding_revisions"] = _with_revision(case, session, previous_session, previous, current, basis)
    return deepcopy(session["finding_revisions"][-1]), True
