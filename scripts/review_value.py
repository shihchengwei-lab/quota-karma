"""Pre-spend marginal review value. Evidence judgments remain the agent's duty."""
import re


FIELDS = ("existing_evidence", "gap", "beneficiary", "decision", "check", "cost", "basis")


def assess(record, pr, base=None, head=None):
    """Missing/stale evidence defers; an answered or uneconomic question stops."""
    if not isinstance(record, dict):
        return {"decision": "defer", "reason": "Record marginal review value before recommending or spending."}
    if record.get("pr", "").rstrip("/") != pr.rstrip("/"):
        return {"decision": "defer", "reason": "Review value belongs to another PR."}
    for field, expected in (("base", base), ("head", head)):
        value = record.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value) or (expected and value != expected):
            return {"decision": "defer", "reason": "Reassess review value on the current revisions."}
    for field in FIELDS:
        if not isinstance(record.get(field), str) or not record[field].strip():
            return {"decision": "defer", "reason": f"Explain review value: {field}."}
    sources = record.get("sources")
    if not isinstance(sources, list) or not sources or any(not isinstance(s, str) or not s.strip() for s in sources):
        return {"decision": "defer", "reason": "Cite inspected pre-review evidence."}
    if any(type(record.get(k)) is not bool for k in ("unresolved", "worth_cost")):
        return {"decision": "defer", "reason": "Assess unresolved evidence and marginal value against cost."}
    if not record["unresolved"] or not record["worth_cost"]:
        return {"decision": "stop", "reason": record["basis"]}
    return {"decision": "consider", "reason": record["basis"]}


def require(record, pr, base, head):
    result = assess(record, pr, base, head)
    if result["decision"] != "consider":
        raise ValueError("Review value: " + result["reason"])
