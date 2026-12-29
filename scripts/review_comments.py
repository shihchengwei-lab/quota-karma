"""Build and validate comment artifacts, approvals and their finding references."""

from __future__ import annotations

import hashlib
import re
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

import disclosure
from case_views import (
    _review_sessions,
    _session,
    finding_delivery,
    get_finding,
    formal_comments,
    pending_publications,
    public_comments,
    retired_draft,
    superseded_ids,
)
from review_findings import matches_report
from review_identity import digest, normalize_pr_url
from review_policy import require_policy, require_public_policy


def discard_drafts(session, ids):
    """Changing any member cancels the whole draft, leaving its other findings available."""
    for fid in ids:
        finding = get_finding(session, fid)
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
        evidence = get_finding(session, fid)["evidence"]
        report = {**evidence, "policy": artifact["policy"],
                  "discussion_digest": digest(artifact["snapshot"]),
                  "discussion_check": check["discussion_check"], "why_comment": check["why_comment"],
                  "verification": {**evidence["verification"], "replay": check["recipe"]},
                  "comment": {"draft": artifact["draft"], "snippet": check["snippet"]}}
        reports.append((report, check["receipt"]))
    return reports


def validate_comments(session, pr_url):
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
            finding = get_finding(session, fid)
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


def validate_manual_comments(case: dict) -> None:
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
            finding = get_finding(session, fid)
            if (fid in superseded_ids(session) or finding["channel"] == "private_security"
                    or finding["state"]["kind"] != "disposed"):
                raise ValueError("Comment does not match a reviewer-handled finding")
            linked.add((session["id"], fid))
    if linked != handled:
        raise ValueError("Manual comment links do not match the reviewer-handled findings")


def check_preparation(session, pr_url: str, finding_id: str, report: dict) -> dict:
    """Reject an unrelated finding before replay and again when committing the draft."""
    finding = get_finding(session, finding_id)
    if finding["channel"] not in {"technical", "public"}:
        raise ValueError("Private findings cannot be prepared for publication")
    decision = finding_delivery(session, finding_id) or finding.get("state", {})
    if decision.get("kind") in {"manual", "publication_unknown", "legacy_publication_unknown",
                                "published", "legacy_published", "disposed"}:
        raise ValueError("Finding cannot be prepared again")
    if finding["channel"] == "technical":
        require_public_policy(session, report)
    if not matches_report(finding, report, normalize_pr_url(pr_url), session):
        raise ValueError("Report does not match the finding")
    return finding


def prepare_comment(session, pr_url, ids, reports, replays, snapshot, briefs):
    draft, policy = reports[0]["comment"]["draft"], reports[0]["policy"]
    checks = []
    for fid, report, replay, brief_id in zip(ids, reports, replays, briefs, strict=True):
        finding = check_preparation(session, pr_url, fid, report)
        if (finding["channel"] != "technical" or report["comment"]["draft"] != draft
                or report["policy"] != policy or report["discussion_digest"] != digest(snapshot)):
            raise ValueError("All findings must share the draft, policy and discussion")
        checks.append({"discussion_check": report["discussion_check"], "why_comment": report["why_comment"],
                       "brief_id": brief_id,
                       "snippet": report["comment"]["snippet"], "recipe": report["verification"]["replay"],
                       "receipt": replay_receipt(replay)})
    body = {"draft": draft, "snapshot": snapshot, "policy": policy, "checks": checks}
    artifact = {"id": _artifact_id(session, ids, body), **body}
    discard_drafts(session, ids)
    session.setdefault("comments", []).append({"kind": "prepared", "finding_ids": ids, "artifact": artifact})
    return artifact


def approve_prepared(session, finding_id: str, prepared_id: str,
                     *, user_event: dict[str, str]) -> dict[str, Any]:
    state = finding_delivery(session, finding_id)
    if not state or state["kind"] != "prepared" or state["artifact"]["id"] != prepared_id:
        raise ValueError("Only the currently displayed draft can be approved")
    disclosure.check_artifact(state["artifact"])
    if not isinstance(user_event.get("reference"), str) or user_event.get("kind") != "explicit_user_instruction" or not user_event["reference"].strip():
        raise ValueError("Approval requires an explicit user instruction")
    for prior in session.get("undelivered", []):
        approval = prior["delivery"].get("approval", {})
        if approval.get("user_event", {}).get("reference", "").strip() == user_event["reference"].strip():
            raise ValueError("Obtain fresh approval after non-delivery")
    approval = {"artifact_id": prepared_id, "user_event": deepcopy(user_event),
                "recorded_at": datetime.now(timezone.utc).isoformat()}
    state.update(kind="approved", approval=approval)
    return approval
