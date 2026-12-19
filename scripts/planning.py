"""Read-only triage. Existing requests never grant priority to a new proposal."""

import re

from case_views import pending_publications, project_case
from finding_evidence import required_text
from review_session import normalize_pr_url
from selection import Preferences, check_waiting


def configure(cmd):
    cmd.add_argument("--candidate", help="GitHub issue or PR to check for prior work before selection")
    cmd.add_argument("--capacity", choices=("available", "tight"))
    cmd.add_argument("--project", choices=("clear", "crowded"))
    cmd.add_argument("--impact", choices=("minor", "material"))
    cmd.add_argument("--cost", choices=("check", "change", "ongoing"))
    cmd.add_argument("--benefit", help="Who needs this and what decision or behavior would change?")
    cmd.add_argument("--simplest", help="Cheapest useful check or alternative")
    cmd.add_argument("--extra", help="Evidence justifying the cost above the simplest alternative")


def target(url):
    if not isinstance(url, str):
        raise ValueError("Expected a GitHub issue or PR link.")
    link = re.split(r"[?#]", url)[0].rstrip("/").lower()
    if not re.fullmatch(r"https://github\.com/[a-z0-9_-]+/[a-z0-9_.-]+/(issues|pull)/[1-9][0-9]*", link):
        raise ValueError("Expected a GitHub issue or PR link.")
    repo, kind, number = link.rsplit("/", 2)
    return (repo, int(number)), kind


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


def plan(cases, entries, args, preferences=Preferences()):
    queues = commitments(cases, entries)
    result = {"commitments": queues}
    if args.candidate is None:
        return result

    candidate, candidate_kind = target(args.candidate)
    if args.direct and candidate_kind != "pull":
        raise ValueError("--direct requires a PR.")
    related = []
    waiting = set()
    existing = None
    for state, rows in queues.items():
        for row in rows:
            key, kind = target(row["url"])
            if key[0] != candidate[0]:
                continue
            related.append(dict(row, state=state))
            if state == "waiting" and kind == "pull":
                waiting.add(key)
            if key == candidate and existing is None:
                existing = related[-1]
    reasons = []
    warnings = []
    result.update(candidate=args.candidate, project_contacts=related, reasons=reasons, warnings=warnings)
    check_waiting(len(waiting), preferences, args.direct, reasons, warnings)
    if existing and existing["state"] in ("owed", "requested"):
        reasons.append("Review only this recorded task against current capacity. Defer new scope.")
        return dict(result, decision="follow_up", task=existing)
    result.update(benefit=args.benefit, simplest=args.simplest, extra=args.extra)
    prior = next((case for case in cases if target(case["pr_url"])[0] == candidate
                  and case.get("review", {}).get("kind") != "screened_out"), None)
    if prior:
        result["prior_review"] = {"url": prior["pr_url"], "tracking": project_case(prior)["tracking_state"]}
    if existing or prior:
        reasons.append("Check the existing contact before proposing more work.")
    if args.capacity != "available":
        reasons.append("Confirm room for concurrent replies, revisions and retests across projects.")
    if args.project != "clear":
        reasons.append("Check outstanding decisions and recent contacts before adding project work.")
    if reasons:
        result["decision"] = "defer"
    elif not (args.impact and args.cost and (args.benefit or "").strip() and (args.simplest or "").strip()):
        result["decision"] = "clarify"
        reasons.append("Identify impact, cost, benefit and the cheapest useful check.")
    elif args.cost != "check" and (args.impact == "minor" or not (args.extra or "").strip()):
        result["decision"] = "narrow"
        reasons.append("Limit effort to the cheapest useful check or stop.")
    else:
        result["decision"] = "consider"
        reasons.append("Start with the cheapest useful check. Reassess before expanding.")
    return result
