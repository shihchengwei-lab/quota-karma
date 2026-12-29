"""Check evidence and replay a proposed public comment. The reviewer judges meaning."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from repro_runner import preflight, verify
from finding_evidence import required_text, technical_evidence
from review_identity import canonical, normalize_pr_url
from review_policy import require_public_policy
import feedback
from workspace import Workspace

FENCE = re.compile(r"```[^\n]*\n.+?\n```", re.DOTALL)


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Ambiguous JSON object")
    return fields


def _shows_result(draft: str, value) -> bool:
    if isinstance(value, str):
        return value.replace("\r\n", "\n") in draft
    if isinstance(value, (dict, list)):
        # Match the same typed JSON as the finding, regardless of object key order.
        decoder = json.JSONDecoder(object_pairs_hook=_unique_fields)
        expected = canonical(value)
        opening = "{" if isinstance(value, dict) else "["
        for match in re.finditer(re.escape(opening), draft):
            try:
                shown, _ = decoder.raw_decode(draft, match.start())
                if canonical(shown) == expected:
                    return True
            except (ValueError, RecursionError):
                continue
        return False
    token = json.dumps(value, ensure_ascii=False, allow_nan=False)
    return re.search(r"(?<![\w.+-])" + re.escape(token) + r"(?!\w|\.\d)", draft) is not None


def check_public_report(report: dict, pr_url: str, session: dict) -> None:
    """Validate what can be checked mechanically. Never derive a severity score."""
    technical_evidence(report, normalize_pr_url(pr_url), session)
    require_public_policy(session, report)
    for field in ("discussion_digest", "discussion_check", "why_comment"):
        required_text(report, field)
    if report.get("attribution") not in {"introduced", "promised_fix"}:
        raise ValueError("Resolve PR responsibility or assess a separate issue.")
    preflight(report, require_image=True)
    verification = report["verification"]
    comment = report.get("comment")
    snippet = required_text(comment, "snippet").strip().replace("\r\n", "\n")
    draft = required_text(comment, "draft").replace("\r\n", "\n")
    if not FENCE.fullmatch(snippet) or not snippet.split("\n", 1)[1][:-3].strip():
        raise ValueError("Supply a copyable fenced reproduction.")
    if snippet not in draft or not all(_shows_result(draft, verification[key]) for key in ("expected", "result")):
        raise ValueError("The draft must include the reproduction, expected result and actual result.")


def replay_report(report: dict, pr_url: str, session: dict, workspace: Workspace) -> dict:
    check_public_report(report, pr_url, session)
    return verify(report, scratch=workspace.path(".review-state"))


def main(argv=None) -> int:
    from review_registry import active_session

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("pr")
    parser.add_argument("report", type=Path)
    args = parser.parse_args(argv)
    try:
        ws = Workspace.open(args.workspace)
        report = ws.read_json(args.report)
        session = active_session(ws, args.pr)
        feedback.brief(ws, report, "pr", session=session)
        check_public_report(report, args.pr, session)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}))
        return 1
    print(json.dumps({"valid": True, "replayed": False, "approved": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
