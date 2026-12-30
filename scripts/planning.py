"""Read-only triage. Existing requests never grant priority to a new proposal."""

from datetime import datetime, timezone

from adoption import human, instant
from selection import Preferences, check_workflow
from workload import check_waiting, commitments, project_load, target


def assess_run(pr, assessment):
    """Advise on one optional experiment. Never execute or settle a review."""
    if not isinstance(assessment, dict) or assessment.get("pr") != pr:
        raise ValueError("Use an assessment for the selected PR.")
    outcomes = assessment.get("outcomes")
    if (not isinstance(outcomes, dict) or len(outcomes) < 2
            or any(not result.strip() or action not in ("comment", "silent")
                   for result, action in outcomes.items())):
        return {"pr": pr, "decision": "clarify", "reasons": ["Describe distinct outcomes and decisions."]}
    if len(set(outcomes.values())) == 1:
        return {"pr": pr, "decision": "skip",
                "reasons": ["The proposed experiment cannot change the comment decision."]}
    choices = {
        "path": ("plausible", "excluded", "unknown"),
        "responsibility": ("regression", "promised", "unrelated", "unknown"),
        "value": ("actionable", "low", "unknown"),
    }
    for name, allowed in choices.items():
        if assessment.get(name) not in allowed:
            raise ValueError(f"{name} must be one of {allowed}")
    reasons = []
    if assessment["path"] == "excluded":
        reasons.append("Static evidence excludes the proposed failure.")
    if assessment["responsibility"] == "unrelated":
        reasons.append("Consider the existing issue separately from this PR.")
    if assessment["value"] == "low":
        reasons.append("The result would not justify the author's time.")
    for field in ("trigger", "basis", "benefit"):
        text = assessment.get(field)
        if not isinstance(text, str) or not text.strip():
            return {"pr": pr, "decision": "clarify", "reasons": [f"Explain {field}."]}
    if reasons:
        return {"pr": pr, "decision": "skip", "reasons": reasons}
    gaps = [key for key in choices if assessment[key] == "unknown"]
    if gaps:
        return {"pr": pr, "decision": "clarify", "reasons": gaps}
    return {"pr": pr, "decision": "recommend", "outcomes": outcomes}


def configure(cmd):
    cmd.add_argument("--candidate", help="GitHub issue or PR to check for prior work before selection")
    cmd.add_argument("--capacity", choices=("available", "tight"))
    cmd.add_argument("--project", choices=("clear", "crowded"))
    cmd.add_argument("--impact", choices=("minor", "material"))
    cmd.add_argument("--cost", choices=("check", "change", "ongoing"))
    cmd.add_argument("--benefit", help="Who needs this and what decision or behavior would change?")
    cmd.add_argument("--simplest", help="Cheapest useful check or alternative")
    cmd.add_argument("--extra", help="Evidence justifying the cost above the simplest alternative")


def issue_demand(assessment, days, cutoff, opened=None):
    """Evaluate classified demand, independently of technical evidence and activity timestamps."""
    evidence = assessment.get("demand", {})
    if not isinstance(evidence, dict):
        raise ValueError("Expected an issue demand object")
    created = evidence.get("createdAt")
    if not (opened or created):
        return "clarify", "Supply the issue creation time to check demand."
    try:
        start = instant(opened or created)
        if start > cutoff or (created and instant(created) != start):
            return "clarify", "Reconcile the issue creation time with discovery and the selection date."
    except (AttributeError, TypeError, ValueError):
        return "clarify", "Provide the original issue creation time with timezone."
    if (cutoff - start).days < days:
        return "consider", "Recent issue"
    signals = evidence.get("signals")
    if not isinstance(signals, list):
        return "clarify", "Check recent user or maintainer demand for this older issue."
    incomplete = False
    for signal in signals:
        if not isinstance(signal, dict):
            raise ValueError("Expected a demand signal object")
        if signal.get("kind") not in ("maintainer_request", "user_impact"):
            continue
        try:
            at = instant(signal["createdAt"])
        except (KeyError, AttributeError, TypeError, ValueError):
            incomplete = True
            continue
        if not start <= at <= cutoff or (cutoff - at).days >= days:
            continue
        actor = signal.get("author")
        if not isinstance(actor, dict) or not all(isinstance(v, str) and v.strip() for v in (
                actor.get("login"), actor.get("__typename"), signal.get("url"), signal.get("basis"))):
            incomplete = True
            continue
        if human(signal):
            return "consider", signal["url"]
    if incomplete:
        return "clarify", "Verify the date, human author, source and basis of the demand signal."
    return "skip", "No current demand within the configured window. A remaining gap alone is insufficient."


def plan(cases, entries, args, preferences=Preferences(), assessment=None, *,
         demand_days=None, cutoff=None, opened=None):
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
    else:
        check_workflow(args.candidate, assessment, args.direct, reasons, warnings)
    if args.capacity != "available":
        reasons.append("Confirm room for concurrent replies, revisions and retests across projects.")
    if args.project != "clear":
        reasons.append("Check outstanding decisions and recent contacts before adding project work.")
    if reasons:
        result["decision"] = "defer"
        return result
    if candidate_kind == "issues" and demand_days is not None:
        decision, reason = issue_demand(assessment, demand_days, cutoff or datetime.now(timezone.utc), opened)
        if decision != "consider":
            reasons.append(reason)
            return dict(result, decision=decision)
        result["demand_basis"] = reason
    if not (args.impact and args.cost and (args.benefit or "").strip() and (args.simplest or "").strip()):
        result["decision"] = "clarify"
        reasons.append("Identify impact, cost, benefit and the cheapest useful check.")
    elif args.cost != "check" and (args.impact == "minor" or not (args.extra or "").strip()):
        result["decision"] = "narrow"
        reasons.append("Limit effort to the cheapest useful check or stop.")
    else:
        result["decision"] = "consider"
        reasons.append("Start with the cheapest useful check. Reassess before expanding.")
    return result
