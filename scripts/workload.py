"""Read-only project contacts and waiting limits shared by planning and review."""

import re

from case_views import pending_publications, project_case, public_comments
from follow_up import tracking
from finding_evidence import required_text
from review_identity import normalize_pr_url


def target(url):
    if not isinstance(url, str):
        raise ValueError("Expected a GitHub issue or PR link.")
    link = re.split(r"[?#]", url)[0].rstrip("/").lower()
    if not re.fullmatch(r"https://github\.com/[a-z0-9_-]+/[a-z0-9_.-]+/issues/[1-9][0-9]*", link):
        link = normalize_pr_url(url)
    repo, kind, number = link.rsplit("/", 2)
    return (repo, number), kind


def reviewed(case):
    return case.get("review", {}).get("kind") != "screened_out"


def commitments(cases, entries):
    if not isinstance(entries, list):
        raise ValueError("commitments.json must contain a list.")
    queues = {"owed": [], "requested": [], "waiting": [], "recent": []}
    seen = set()
    for case in cases:
        url = normalize_pr_url(case["pr_url"])
        action = (case.get("lifecycle") or {}).get("next_action")
        if action == "author_or_maintainer":
            queues["waiting"].append({"url": url, "task": "Await review response"})
        view = project_case(case)
        active = view["review_completion"]["state"] == "active"
        uncertain = pending_publications(case)
        if uncertain:
            queues["owed"].append({"url": url, "task": "Reconcile uncertain publication before posting"})
        elif action == "reviewer" or active:
            queues["owed"].append({"url": url, "task": "Check review status"})
        elif not action and view["tracking_state"] == "tracking":
            queues["recent"].append({"url": url, "task": "Confirm who acts next on this legacy review"})
        if view["tracking_state"] == "tracking" or active or uncertain:
            seen.add(target(url)[0])
    for entry in entries:
        url = required_text(entry, "url")
        key, _ = target(url)
        if key in seen:
            raise ValueError(f"Duplicate or already tracked commitment: {url}")
        seen.add(key)
        state = required_text(entry, "state")
        if state not in queues:
            raise ValueError(f"Unknown commitment state: {state}")
        queues[state].append({"url": url, "task": required_text(entry, "task")})
    return queues


def check_waiting(waiting, preferences, direct, reasons, warnings):
    if waiting >= preferences.waiting_limit:
        (warnings if direct else reasons).append(f"Awaiting replies on {waiting} PRs in this repository.")


def project_load(cases, queues, candidate):
    """Separate current commitments from prior contact, even for the same PR."""
    repo, number = candidate
    existing = None
    related = []
    waiting = set()
    for state, rows in queues.items():
        for row in rows:
            key, kind = target(row["url"])
            if key[0] != repo:
                continue
            related.append(dict(row, state=state))
            if key == candidate and existing is None:
                existing = related[-1]
            if state == "waiting" and kind == "pull":
                waiting.add(key)

    result = {"project_contacts": related, "waiting_prs": len(waiting), "candidate_contact": existing}
    archived = []
    for case in cases:
        url = normalize_pr_url(case["pr_url"])
        if url.rsplit("/pull/", 1)[0] != repo:
            continue
        if url == f"{repo}/pull/{number}" and reviewed(case):
            result["prior_review"] = {"url": url, "tracking": project_case(case)["tracking_state"]}
        if not case.get("lifecycle") or tracking(case["lifecycle"]) != "archived":
            continue
        comments = [{"url": item["url"], "recorded_at": item.get("recorded_at")}
                    for item in public_comments(case)]
        if comments:
            archived.append({"url": url, "comments": comments,
                             "author_action": case["lifecycle"]["author_action"],
                             "fix_status": case["lifecycle"]["fix_status"]})
    return dict(result, archived_contacts=archived)
