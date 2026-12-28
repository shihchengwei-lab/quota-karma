"""Compare a short list after planning. No publishing or review execution."""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import contact_limits
from adoption import DEFAULT, compare
from planning import plan
from response_sample import sample
from workspace import Workspace
from workload import target


def settings(ws):
    text = ws.strategy.read_text("utf-8-sig")
    blocks = re.findall(r"^```adoption\n(.+?)\n```$", text, re.M | re.S)
    if len(blocks) > 1 or (not blocks and "```adoption" in text):
        raise ValueError("Expected one complete adoption policy")
    config = {**DEFAULT, **(json.loads(blocks[0]) if blocks else {})}
    if type(config["prefer_partnership"]) is not bool:
        raise ValueError("prefer_partnership must be a boolean")
    for mode in ("review", "submit"):
        kinds = [k for group in config[mode] for k in group]
        if len(kinds) != len(set(kinds)) or any(not group for group in config[mode]):
            raise ValueError("Each contribution type needs a unique priority")
    return config


def eligible(ws, cases, entries, mode, items, config):
    if mode not in ("review", "submit"):
        raise ValueError("Choose review or submit")
    passed, skipped, seen = [], [], set()
    for row in items:
        url = row["candidate"]
        key, kind = target(url)
        if key in seen:
            continue
        seen.add(key)
        if ((mode == "review" and kind != "pull") or (mode == "submit" and kind != "issues")
                or key[0].split("/")[3] in config["exclude"] or row.get("excluded") is not False):
            skipped.append([url, "excluded or wrong scope"])
            continue
        args = SimpleNamespace(**{k: row.get(k) for k in
            ("candidate", "capacity", "project", "impact", "cost", "benefit", "simplest", "extra")},
            direct=False)
        result = plan(cases, entries, args, assessment=ws.read_json(row["policy"]))
        if (result["decision"] != "consider" or args.impact != "material"
                or args.cost not in ("check", "change", "ongoing")):
            skipped.append([url, result["decision"], result["reasons"]])
        else:
            reason = contact_limits.reason(ws, row.get("author"), url)
            if reason:
                skipped.append([url, "defer", [reason]])
            else:
                passed.append(row)
    return passed, skipped


def run(ws, batch, fetch):
    config = settings(ws)
    cases = ws.read_json("review-cases.json")["cases"]
    mode = batch["mode"]
    fresh = not cases and not ws.path("commitments.json").exists()
    entries = [] if fresh else ws.read_json("commitments.json")
    passed, skipped = eligible(ws, cases, entries, mode, batch["items"], config)
    cutoff = datetime.now(timezone.utc)
    history = ws.read_json(config["history"]) if config.get("history") else []
    # Current lifecycle facts are only used in live comparisons, never backdated.
    for case in cases:
        life = case.get("lifecycle") or {}
        if life.get("author_action") in ("fixed", "acted", "reproduced"):
            history.append(dict(mode="review", url=case["pr_url"],
                                at=cutoff.isoformat(), result="accepted"))
    viewer = batch["viewer"]
    if mode == "review" and any(row["author"].lower() == viewer.lower() for row in passed):
        raise ValueError("Only compare reviews of other authors")
    calls = 0

    def lookup(repo, author):
        nonlocal calls
        data, count = sample(ws, repo, author, cutoff, viewer, fetch)
        calls += count
        return data

    rows = compare(passed, mode, history, cutoff, config, viewer, lookup)
    return dict(mode=mode, as_of=cutoff.isoformat(), queries=calls, skipped=skipped, order=rows,
                warnings=["No external ledger. Confirm project workload before recommending."] if fresh else [])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--input", required=True)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing public samples via gh")
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    ws = Workspace.open(args.workspace)
    result = run(ws, ws.read_json(args.input), args.fetch)
    if not args.evidence:
        for row in result["order"]:
            row.pop("evidence")
    print(json.dumps(result, ensure_ascii=False, indent=2))
