"""The facts of a finding survive changes to a proposed comment or its delivery."""

import json
import re

CAUTION = re.compile(
    r"\b(?:security vulnerabilit(?:y|ies)|vulnerable|exploit(?:able)?|"
    r"auth(?:entication|orization)? bypass|privilege escalation|credentials?|"
    r"forged identity|spoofing|attacker-controlled|unauthori[sz]ed access|"
    r"secret leak|token leak|remote code execution|RCE)\b",
    re.IGNORECASE,
)


def required_text(record: dict, field: str) -> str:
    value = record.get(field) if isinstance(record, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {field}.")
    return value


def checked_results(verification: dict) -> tuple:
    """Keep observed JSON values in their native types from replay through storage."""
    if not isinstance(verification, dict) or not {"expected", "result"} <= verification.keys():
        raise ValueError("Missing expected or observed result")
    expected, actual = verification["expected"], verification["result"]
    for value in (expected, actual):
        if isinstance(value, str) and not value.strip():
            raise ValueError("Empty expected or observed result")
        json.dumps(value, allow_nan=False)
    if expected == actual or (isinstance(expected, str) and isinstance(actual, str)
                              and expected.strip() == actual.strip()):
        raise ValueError("The oracle needs different expected and actual results")
    return expected, actual


def technical_evidence(report: dict, pr_url: str, session: dict) -> dict:
    """Select the immutable observation. Publication policy and replay are checked separately."""
    if not isinstance(report, dict):
        raise ValueError("Expected a report object.")
    if report.get("security") != "non_security" or CAUTION.search(
        json.dumps({k: report.get(k) for k in ("trigger", "impact", "comment")}, ensure_ascii=False)
    ):
        raise ValueError("Stop public review of this finding. Consult the official private reporting channel.")
    if required_text(report, "pr_url").rstrip("/").casefold() != pr_url.casefold():
        raise ValueError("Different PR in report.")
    if (session["base"], session["head"]) != (report.get("base_commit"), report.get("head_commit")):
        raise ValueError("Report revisions do not match this review.")
    evidence = {key: required_text(report, key) for key in (
        "base_commit", "head_commit", "security", "security_basis", "trigger", "usage_evidence",
        "expectation_basis", "impact", "attribution", "attribution_basis",
    )}
    evidence["pr_url"] = pr_url
    verification = report.get("verification")
    expected, actual = checked_results(verification)
    evidence["verification"] = {"expected": expected, "result": actual}
    if "confirmation_basis" in verification:
        evidence["verification"]["confirmation_basis"] = required_text(verification, "confirmation_basis")
    return evidence
