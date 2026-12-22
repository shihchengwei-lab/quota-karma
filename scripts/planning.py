"""Read-only triage. Existing requests never grant priority to a new proposal."""

from selection import Preferences
from workload import check_waiting, commitments, project_load, target


def configure(cmd):
    cmd.add_argument("--candidate", help="GitHub issue or PR to check for prior work before selection")
    cmd.add_argument("--capacity", choices=("available", "tight"))
    cmd.add_argument("--project", choices=("clear", "crowded"))
    cmd.add_argument("--impact", choices=("minor", "material"))
    cmd.add_argument("--cost", choices=("check", "change", "ongoing"))
    cmd.add_argument("--benefit", help="Who needs this and what decision or behavior would change?")
    cmd.add_argument("--simplest", help="Cheapest useful check or alternative")
    cmd.add_argument("--extra", help="Evidence justifying the cost above the simplest alternative")


def plan(cases, entries, args, preferences=Preferences()):
    queues = commitments(cases, entries)
    result = {"commitments": queues}
    if args.candidate is None:
        return result

    candidate, candidate_kind = target(args.candidate)
    if args.direct and candidate_kind != "pull":
        raise ValueError("--direct requires a PR.")
    result.update(project_load(cases, queues, candidate))
    existing = result["candidate_contact"]
    reasons = []
    warnings = []
    result.update(candidate=args.candidate, reasons=reasons, warnings=warnings)
    check_waiting(result["waiting_prs"], preferences, args.direct, reasons, warnings)
    if existing and existing["state"] in ("owed", "requested"):
        reasons.append("Review only this recorded task against current capacity. Defer new scope.")
        return dict(result, decision="follow_up", task=existing)
    result.update(benefit=args.benefit, simplest=args.simplest, extra=args.extra)
    if existing or "prior_review" in result:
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
