"""Decide what the first report can recommend before composing a public message."""

from finding_evidence import CAUTION, checked_results, required_text
from review_policy import require_policy, require_public_policy
from review_identity import digest, normalize_pr_url
from review_registry import active_session


GUIDANCE = {
    "evidence": "Lead with the observed effect and limits. Leave the decision to the reader.",
    "project_decision": "Address maintainers. Explain the choice, its tradeoff and what follows.",
    "offer": "State what you can contribute and the next step you can take. Do not assume assignment.",
}


def assess_comment(report, *, session=None):
    """Assess one claim. Preserve private observations even when a decision is missing."""
    if report.get("security") != "non_security" or any(
            CAUTION.search(str(report.get(k, ""))) for k in ("trigger", "impact")):
        return {"decision": "keep_private", "restricted": True,
                "reason": "Stop public handling. Check the reporting route."}

    result = _value(report)
    try:
        if session is None:
            require_policy(report.get("policy"), public=True)
        else:
            policy = report.get("policy", (session.get("authorization") or {}).get("policy"))
            require_public_policy(session, {"policy": policy})
    except ValueError as exc:
        # A private-only grant says nothing about whether the evidence would help.
        return dict(result, value_decision=result["decision"], value_reason=result["reason"],
                    decision="keep_private", reason=str(exc))
    return result


def _value(report):
    facts = {k: report.get(k) for k in (
        "trigger", "usage_evidence", "expectation_basis", "impact", "attribution",
        "attribution_basis", "discussion_check", "why_comment",
    )}
    value = report.get("comment_value")

    def result(decision, reason):
        if decision in ("keep_private", "assess_issue") and isinstance(value, dict):
            control = value.get("countercheck")
            if isinstance(control, str) and control.strip():
                reason += " " + control.strip()
        return {"decision": decision, "reason": reason, **facts, "comment_value": value}

    if not isinstance(value, dict):
        return result("clarify", "Assess comment value before recommending a message.")
    if value.get("use") == "artificial":
        return result("keep_private", "Only a constructed input is established for this trigger.")
    if value.get("contract") == "as_designed":
        return result("keep_private", "The observed behavior matches the contract.")
    if value.get("benefit") == "covered":
        return result("keep_private", "The discussion already covers the effect and evidence.")
    if value.get("benefit") == "low":
        return result("keep_private", "The proposed message would add too little to this discussion.")
    if value.get("use") != "supported":
        return result("clarify", "Establish how a supported operation reaches the trigger.")
    if value.get("contract") != "violated":
        return result("clarify", "Establish what the project promises and how the result differs.")
    if value.get("benefit") not in ("decision", "saved_work"):
        return result("clarify", "Identify the decision this changes or verification it saves.")
    try:
        for field in facts:
            required_text(facts, field)
        required_text(value, "countercheck")
        if facts["attribution"] in ("introduced", "promised_fix"):
            required_text(report, "discussion_digest")
        if "verification" in report:
            checked_results(report["verification"])
    except ValueError as exc:
        return result("clarify", str(exc))
    if facts["attribution"] == "pre_existing":
        return result("assess_issue", "Outside this PR. Check the separate issue criteria first.")
    if facts["attribution"] not in ("introduced", "promised_fix"):
        return result("clarify", "Resolve what changed or which explicit promise remains unmet.")
    return result("pr_comment", facts["why_comment"])


def _snapshot(ws, stage, record, *, save=False):
    """Use the same inputs across steps without making people copy identifiers."""
    key = digest(record)
    path = f".review-state/feedback/{stage}/{key}.json"
    if save:
        ws.create_json(path, record)
    elif not ws.path(path).is_file() or digest(ws.read_json(path)) != key:
        raise ValueError(f"Run {stage} for the current evidence before drafting.")
    return key


def before_draft(report, kind):
    if not isinstance(report, dict) or report.get("kind", kind) != kind:
        raise ValueError(f"Expected a {kind} report.")
    comment = report.get("comment", {})
    if not isinstance(comment, dict) or report.get("body") or report.get("draft") or comment.get("draft"):
        raise ValueError("Assess the evidence and plan the message before writing the body.")


def _observation(report):
    # A replay recipe can be supplied later. A different result needs a new judgment.
    check = report.get("verification", {})
    if not isinstance(check, dict):
        raise ValueError("Expected a verification object.")
    return {k: check[k] for k in ("expected", "result", "confirmation_basis") if k in check}


def first_report(ws, report, *, session=None, save=True):
    if save:
        before_draft(report, "pr")
    url = normalize_pr_url(required_text(report, "pr_url"))
    if session is None:
        session = active_session(ws, url, optional=True)
    if session and (session["base"], session["head"]) != (report.get("base_commit"), report.get("head_commit")):
        raise ValueError("Report revisions do not match this review.")
    assessment = assess_comment(report, session=session)
    if not save and assessment["decision"] != "pr_comment":
        raise ValueError("No PR draft. " + assessment["reason"])
    if assessment.get("restricted"):
        return assessment
    record = dict(pr=url, session=session["id"] if session else None,
                  base=required_text(report, "base_commit"), head=required_text(report, "head_commit"),
                  discussion=report.get("discussion_digest"), observation=_observation(report),
                  assessment=assessment)
    key = _snapshot(ws, "assess-comment", record, save=save)
    return dict(assessment, assessment_id=key)


def _reader(report):
    brief = report.get("brief")
    reader = required_text(brief, "reader")
    purpose = required_text(brief, "purpose")
    required_text(brief, "decision")
    required_text(brief, "next_action")
    if reader not in ("author", "reporter", "maintainers", "contributors"):
        raise ValueError("Identify the reader's role in this discussion.")
    if purpose not in GUIDANCE:
        raise ValueError("Share evidence, ask for a project decision or offer your own work.")
    if purpose == "project_decision":
        if reader != "maintainers":
            raise ValueError("Direct project decisions to maintainers.")
        required_text(brief, "tradeoff")
    return brief


def brief(ws, report, kind, *, save=False, session=None):
    """Record a plan without prose. Recheck it at every new preview and preparation."""
    if kind not in ("pr", "issue") or report.get("kind", kind) != kind:
        raise ValueError("Use the intended PR or issue destination.")
    if save:
        before_draft(report, kind)
    require_policy(report.get("policy"), public=True)
    plan = _reader(report)
    evidence = report.get("evidence")
    if not isinstance(evidence, dict) or evidence.get("kind") not in ("static", "tested"):
        raise ValueError("Record static review or completed testing.")
    required_text(evidence, "basis")
    if kind == "pr":
        context = {"assessment": first_report(ws, report, save=False, session=session)["assessment_id"]}
    else:
        if evidence["kind"] != "tested":
            raise ValueError("An issue needs tested evidence.")
        if ("issue" in report) == ("repository" in report):
            raise ValueError("Supply one destination, either an existing issue or a repository.")
        target = "issue" if "issue" in report else "repository"
        context = {target: required_text(report, target), "head": required_text(report, "head_commit"),
                   "observation": _observation(report)}
    record = dict(kind=kind, context=context, evidence=evidence, policy=report["policy"], brief=plan)
    key = _snapshot(ws, "brief", record, save=save)
    return {"brief_id": key, "brief": plan, "guidance": GUIDANCE[plan["purpose"]], "approved": False}
