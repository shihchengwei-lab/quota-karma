"""Initialize and inspect a private workspace. No network access or model calls."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from adoption import review_adopted
from case_views import project_case, render_views
from follow_up import FIELDS
from review_registry import empty_registry, load_registry
from review_session import ReviewStore
from workspace import Workspace


def initialize(root: Path, *, release: dict | None = None) -> Workspace:
    ws = Workspace.initialize(root, empty_registry(), release=release)
    ReviewStore(ws).refresh_views()
    return ws


def check_views(workspace: Workspace, data: dict) -> list[str]:
    stale = []
    for name, expected in render_views(data).items():
        path = workspace.path(name)
        if not path.is_file() or path.read_text(encoding="utf-8") != expected:
            stale.append(name)
    return stale


def statistics(data: dict) -> dict:
    """Only export aggregate values. Never echo PR URLs, notes or free text."""
    records = [project_case(item) for item in data["cases"]]
    included = [case for case in records if case["included_in_review_metrics"]]
    comments = [case["lifecycle"] for case in included if case["public_comments"]]
    total, posted = len(included), len(comments)
    confirmed = sum(life["technical_result"] == "confirmed" for life in comments)
    acted = sum(life["author_action"] in {"reproduced", "acted", "fixed"} for life in comments)
    adopted = sum(review_adopted(life["author_action"], life["fix_status"]) for life in comments)
    states = Counter(c["review_completion"]["state"] for c in included)

    def pct(count, denominator):
        return round(100 * count / denominator, 1) if denominator else None

    return {
        "as_of": datetime.now(timezone.utc).isoformat(),
        "included": total, "completed": states["completed"], "legacy_unknown": states["legacy_unknown"],
        "technical_findings": sum(c["technical_findings"] for c in included),
        "confirmed_observations": sum(c["confirmed_observations"] for c in included),
        "reviews_with_recorded_findings": sum(bool(c["technical_findings"]) for c in included),
        "reviews_with_confirmed_observations": sum(bool(c["confirmed_observations"]) for c in included),
        "commented": posted, "no_comment": total - posted, "no_comment_percent": pct(total - posted, total),
        "technical_confirmed": confirmed, "technical_confirmation_percent": pct(confirmed, posted),
        "author_acted": acted, "author_action_percent": pct(acted, posted),
        "author_reproduced_only": sum(life["author_action"] == "reproduced" for life in comments),
        "author_adopted": adopted, "author_adoption_percent": pct(adopted, posted),
        "fix_verified": sum(life["fix_status"] == "verified" for life in comments),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init", help="Create a private workspace or finish setup.")
    commands.add_parser("check", help="Verify the case registry and generated views.")
    commands.add_parser("refresh", help="Restore the generated views from the registry.")
    commands.add_parser("stats", help="Calculate the current aggregate snapshot.")
    link = commands.add_parser("link-revision", help="Link two recorded versions in a completed review.")
    link.add_argument("pr")
    for field in ("session", "previous", "current", "basis"):
        link.add_argument("--" + field, required=True)
    link.add_argument("--previous-session", help="Session of the earlier observation, if different.")
    update = commands.add_parser("update-lifecycle")
    update.add_argument("pr")
    for field, choices in FIELDS.items():
        update.add_argument("--" + field.replace("_", "-"), choices=sorted(choices))
    update.add_argument("--outcome", choices=("closed", "pending"), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        ws = initialize(args.workspace) if args.action == "init" else Workspace.open(args.workspace)
        if args.action == "link-revision":
            result = ReviewStore(ws).link_revision(args.pr, args.session, args.previous, args.current,
                                                   args.basis, args.previous_session)
        elif args.action == "update-lifecycle":
            result = ReviewStore(ws).update_lifecycle(
                args.pr, **{field: getattr(args, field) for field in (*FIELDS, "outcome")
                            if getattr(args, field) is not None}
            )
        elif args.action == "stats":
            result = statistics(load_registry(ws))
        else:
            if args.action == "refresh":
                ReviewStore(ws).refresh_views()
            data = load_registry(ws)
            stale = check_views(ws, data)
            result = {"valid": not stale, "workspace": str(ws.root), "cases": len(data["cases"]),
                      "stale_views": stale}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result = {"valid": False, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("valid", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
