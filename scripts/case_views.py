"""Project case records into private lists. No view is an input to the ledger."""

from __future__ import annotations

from typing import Any

import follow_up
from workspace import Workspace

VIEW_NAMES = {
    "tracking": "PR-review-log.md",
    "archived": "PR-review-archive.md",
    "no_comment": "PR-review-no-comment.md",
}
HEADER = "<!-- Quota Karma generated view. Edit the case record instead. -->\n"


def _review_sessions(case: dict[str, Any]) -> list[dict[str, Any]]:
    review = case.get("review", {})
    return review.get("sessions", []) if review.get("kind") == "sessions" else []


def _session(case: dict[str, Any], wanted: str | None = None) -> dict[str, Any]:
    if not case:
        raise ValueError("Unknown PR. Start a session first.")
    review = case.get("review", {})
    if review.get("kind") != "sessions":
        raise ValueError("No review session")
    wanted = wanted or review.get("current_session_id")
    for item in review.get("sessions", []):
        if item.get("id") == wanted:
            return item
    raise ValueError("Session not found")


def review_state(case: dict[str, Any]) -> str:
    review = case.get("review", {})
    if review.get("kind") != "sessions":
        return review.get("kind", "invalid")
    kind = _session(case)["status"]["kind"]
    return {"reviewing": "active", "completed": "completed", "user_stopped": "user_stopped",
            "superseded": "superseded"}.get(kind, "invalid")


def superseded_ids(session):
    return {item["previous"] for item in session.get("finding_revisions", [])
            if item["previous_session"] == session["id"]}


def current_findings(session):
    """Only an explicit revision link retires a version. Private findings still count."""
    retired = superseded_ids(session)
    return [item for item in session["findings"] if item["id"] not in retired]


def finding_groups(case):
    """Use the original observation as the stable identity, preserving every version ID."""
    groups, roots = {}, {}
    for session in _review_sessions(case):
        parents = {link["current"]: (link["previous_session"], link["previous"])
                   for link in session.get("finding_revisions", [])}
        for finding in session["findings"]:
            if finding["channel"] != "technical":
                continue
            fid = finding["id"]
            key = session["id"], fid
            root = roots[parents[fid]] if fid in parents else key
            roots[key] = root
            groups.setdefault(root, []).append((session["id"], finding))
    return groups


def finding_summary(case):
    return [{"root_session": sid, "root_id": root, "session": versions[-1][0],
             "current_id": versions[-1][1]["id"], "versions": len(versions),
             "first_recorded_at": versions[0][1].get("recorded_at"),
             "last_recorded_at": versions[-1][1].get("recorded_at"),
             "source": versions[-1][1]["source"]}
            for (sid, root), versions in finding_groups(case).items()]


def retired_draft(comment, retired):
    return comment["kind"] in {"prepared", "approved"} and not retired.isdisjoint(comment["finding_ids"])


def formal_comments(session):
    """Expose old single-finding states alongside session comments without rewriting history."""
    retired = superseded_ids(session)
    for finding in session["findings"]:
        if finding["id"] in retired:
            continue
        state = finding.get("state", {})
        if state.get("kind") in {"prepared", "approved", "publication_unknown", "published",
                                 "legacy_publication_unknown", "legacy_published"}:
            yield [finding["id"]], state
    for comment in session.get("comments", []):
        if comment["kind"] != "manual" and not retired_draft(comment, retired):
            yield comment["finding_ids"], comment


def get_finding(session: dict[str, Any], finding_id: str) -> dict[str, Any]:
    for item in session["findings"]:
        if item["id"] == finding_id:
            return item
    raise ValueError(f"Unknown finding: {finding_id}")


def finding_delivery(session, fid):
    if fid in superseded_ids(session):
        raise ValueError("Use the current version of this finding.")
    for ids, state in formal_comments(session):
        if fid in ids:
            return state
    return next((c for c in session.get("comments", []) if c["kind"] == "manual" and fid in c["finding_ids"]), None)


def pending_publications(case: dict):
    return [(session, ids, state) for session in _review_sessions(case)
            for ids, state in formal_comments(session)
            if state["kind"] in {"publication_unknown", "legacy_publication_unknown"}]


def public_comments(case: dict[str, Any]) -> list[dict[str, Any]]:
    comments = list(case.get("legacy_public_comments", []))
    comments.extend(case.get("manual_comments", []))
    for session in _review_sessions(case):
        comments.extend(c for c in session.get("comments", []) if c["kind"] == "manual")
        comments.extend(state["publication"] for _, state in formal_comments(session)
                        if state["kind"] in {"published", "legacy_published"})
    return list({item["url"]: item for item in comments}.values())


def private_referral_only(case: dict) -> bool:
    review = case.get("review", {})
    findings = [
        finding
        for session in review.get("sessions", [])
        for finding in session.get("findings", [])
    ]
    referred = any(
        result["triage"].get("reason") == "official_channel"
        for session in _review_sessions(case)
        for part in session["slices"]
        for result in part["results"]
    )
    return (referred or bool(findings)) and all(
        finding.get("channel") == "private_security" for finding in findings
    )


def project_case(case: dict[str, Any]) -> dict[str, Any]:
    projected = case.copy()
    state = review_state(case)
    included_in_review_metrics = state in {"completed", "legacy_unknown"} and not private_referral_only(case)
    observations = [versions[-1][1]["evidence"] for versions in finding_groups(case).values()]
    comments = public_comments(case)
    lifecycle = case.get("lifecycle")
    if lifecycle:
        projected["lifecycle"] = follow_up.project(lifecycle)
        outcome = projected["lifecycle"]["outcome"]
        tracking = follow_up.tracking(lifecycle)
    elif case.get("legacy_projection"):
        outcome = case["legacy_projection"].get("outcome", "no_comment")
        tracking = case["legacy_projection"].get("tracking_state", "no_comment")
    else:
        outcome, tracking = "no_comment", "no_comment"
    reviewed_at = None
    if case.get("review", {}).get("kind") == "sessions":
        current = next(item for item in case["review"]["sessions"]
                       if item["id"] == case["review"]["current_session_id"])
        reviewed_at = current.get("status", {}).get("at") if state == "completed" else None
    projected.update(
        outcome=outcome, tracking_state=tracking,
        reviewed_at=reviewed_at,
        public_comments=comments,
        comment_url=comments[0]["url"] if comments else None,
        comment_urls=[item["url"] for item in comments],
        technical_findings=len(observations),
        confirmed_observations=sum("confirmation_basis" in item["verification"] for item in observations),
        commented_at=comments[0].get("recorded_at") if comments else None,
        review_completion={"state": state},
        included_in_review_metrics=included_in_review_metrics,
    )
    return projected


def render_views(data: dict) -> dict[str, str]:
    rows = {key: [HEADER, f"# {key.replace('_', ' ').title()}\n\n"] for key in VIEW_NAMES}
    for raw in data["cases"]:
        case = project_case(raw)
        if not case["included_in_review_metrics"] and not case["public_comments"]:
            continue
        record = case["tracking_state"]
        url = case["pr_url"]
        label = url.removeprefix("https://github.com/").replace("/pull/", "#")
        links = " ".join(f"[Comment {i}]({item['url']})" for i, item in enumerate(case["public_comments"], 1))
        next_action = (case.get("lifecycle") or {}).get("next_action")
        detail = f"Next: {next_action}" if next_action else case["review_completion"]["state"]
        if case["technical_findings"]:
            detail += f" · Technical findings: {case['technical_findings']} ({case['confirmed_observations']} confirmed)"
        rows[record].append(f"- [{label}]({url}) {detail} {links}".rstrip() + "\n")
    return {VIEW_NAMES[key]: "".join(lines).rstrip() + "\n" for key, lines in rows.items()}


def check_view_targets(ws: Workspace) -> None:
    for name in VIEW_NAMES.values():
        path = ws.path(name)
        if path.exists():
            with path.open("r", encoding="utf-8") as handle:
                if handle.readline() != HEADER:
                    raise ValueError(f"Refusing to replace a handwritten file: {name}")


def refresh_views(ws: Workspace, data: dict) -> None:
    check_view_targets(ws)
    for name, text in render_views(data).items():
        path = ws.path(name)
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            ws.replace_generated(name, text)
