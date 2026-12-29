"""Compare a short list after planning. No publishing or review execution."""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import contact_limits
import exploration
import review_value
from adoption import DEFAULT, compare, instant
from case_views import finding_groups
from planning import plan
from response_sample import sample
from review_registry import load_registry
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
        assessment = ws.read_json(row["policy"])
        result = plan(cases, entries, args, assessment=assessment)
        if (result["decision"] != "consider" or args.impact != "material"
                or args.cost not in ("check", "change", "ongoing")):
            skipped.append([url, result["decision"], result["reasons"]])
        else:
            reason = contact_limits.reason(ws, row.get("author"), url)
            if reason:
                skipped.append([url, "defer", [reason]])
            else:
                if mode == "review":
                    value = review_value.assess(row.get("review_value"), url)
                    if value["decision"] != "consider":
                        skipped.append([url, value["decision"], [value["reason"]]])
                        continue
                passed.append(row)
    return passed, skipped


# These scales have the same meaning for both activities. Never compare a
# repository response rate to a PR author's reply rate or mix their type tiers.
SCALES = {
    "value": ("high", "material"),
    "uptake": ("supported", "uncertain", "weak"),
    "cost": ("check", "change", "ongoing"),
    "follow_up": ("light", "bounded", "ongoing"),
}
MODES = ("submit", "review")


def text(record, field):
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Explain {field} for the comparison")
    return value


def finalist(mode, row, item):
    facts = {key: item.get(key) for key in SCALES}
    for key, options in SCALES.items():
        if facts[key] not in options:
            raise ValueError(f"Choose {key} from {options}")
    return dict(mode=mode, candidate=row["candidate"], benefit=text(item, "benefit"),
                simplest=text(item, "simplest"), basis=text(item, "basis"),
                response=row["level"], partnership=row["partnership"], cooperation=row["cooperation"], **facts)


def choose(finalists, config, tie=None):
    priority = config.get("priority", list(SCALES))
    if not isinstance(priority, list) or sorted(priority) != sorted(SCALES):
        raise ValueError("List each comparison priority exactly once")
    if not finalists:
        return dict(recommendation=None, reason="no finalist in the submitted items")
    if len(finalists) == 1:
        return dict(recommendation=finalists[0]["candidate"], reason="only eligible activity")
    a, b = finalists
    for key in priority:
        scale = SCALES[key]
        if a[key] != b[key]:
            winner, other = sorted(finalists, key=lambda f: scale.index(f[key]))
            return dict(recommendation=winner["candidate"], alternative=other["candidate"],
                        reason=f"{key}: {winner[key]} vs {other[key]}")
    if not tie:
        return dict(recommendation=None, reason="Tie. Supply a candidate and evidence for the deciding tradeoff.")
    if tie.get("candidate") not in (a["candidate"], b["candidate"]):
        raise ValueError("Tie decision must name a finalist")
    return dict(recommendation=tie["candidate"], reason=text(tie, "basis"),
                alternative=next(f["candidate"] for f in finalists if f["candidate"] != tie["candidate"]))


def cooperation_history(cases, records, cutoff):
    """Scope only explicitly attributed responses. Never spread a PR outcome to its findings."""
    by_pr = {}
    history = []
    for case in cases:
        life = case.get("lifecycle") or {}
        if life.get("author_action") in ("acknowledged", "reproduced", "acted", "fixed"):
            history.append(dict(mode="review", url=case["pr_url"], at=cutoff.isoformat(),
                                result=life["author_action"], fix_status=life.get("fix_status", "")))
        by_pr[target(case["pr_url"])[0]] = case
    roots = {}
    for entry in records:
        item = dict(entry)
        if instant(item["at"]) > cutoff:
            continue
        if "root" in item:
            raise ValueError("A finding root is derived from its recorded revisions.")
        if "session_id" in item or "finding_id" in item:
            key, kind = target(item["url"])
            if key not in roots:
                roots[key] = {(sid, finding["id"]): root
                              for root, versions in finding_groups(by_pr.get(key, {})).items()
                              for sid, finding in versions}
            root = roots[key].get((item.get("session_id"), item.get("finding_id")))
            if not root or kind != "pull" or item["mode"] != "review":
                raise ValueError("Use the reviewed PR, session and finding for a scoped response.")
            item["root"] = root
        history.append(item)
    return history


def run(ws, batch, fetch):
    config = settings(ws)
    cases = load_registry(ws)["cases"]
    mode = batch.get("mode", "both")
    paired = mode == "both"
    if paired:
        pools = batch.get("pools", {})
        if set(pools) != set(MODES) or "items" in batch:
            raise ValueError("Explore both submit and review before recommending")
        for pool in pools.values():
            text(pool, "search")
            if not isinstance(pool.get("items"), list):
                raise ValueError("Supply items for each search")
            if not pool["items"]:
                text(pool, "empty_reason")
    elif mode in MODES and "pools" not in batch:
        pools = {mode: batch}
    else:
        raise ValueError("Use both pools or one explicit activity")
    fresh = not cases and not ws.path("commitments.json").exists()
    entries = [] if fresh else ws.read_json("commitments.json")
    cutoff = datetime.now(timezone.utc)
    # Current lifecycle facts are only used in live comparisons, never backdated.
    history = cooperation_history(cases, ws.read_json(config["history"]) if config.get("history") else [], cutoff)
    viewer = batch["viewer"]
    groups = {}
    for activity, pool in pools.items():
        passed, skipped = eligible(ws, cases, entries, activity, pool["items"], config)
        if activity == "review" and any(row["author"].lower() == viewer.lower() for row in passed):
            raise ValueError("Only compare reviews of other authors")
        groups[activity] = (passed, skipped)
    calls = 0

    def lookup(repo, author):
        nonlocal calls
        data, count = sample(ws, repo, author, cutoff, viewer, fetch)
        calls += count
        return data

    ranked, finalists = {}, []
    for activity, (passed, skipped) in groups.items():
        rows = compare(passed, activity, history, cutoff, config, viewer, lookup)
        ranked[activity] = dict(order=rows, skipped=skipped)
        ranked[activity]["coverage"] = exploration.coverage(
            ws, pools[activity], activity, viewer, skipped)
        if paired:
            pool = pools[activity]
            ranked[activity]["search"] = pool["search"]
            if not pool["items"]:
                ranked[activity]["empty_reason"] = pool["empty_reason"]
            if rows:
                best = next(item for item in passed if item["candidate"] == rows[0]["candidate"])
                finalists.append(finalist(activity, rows[0], best))
    result = dict(mode=mode, as_of=cutoff.isoformat(), queries=calls,
                  warnings=["No external ledger. Confirm project workload before recommending."] if fresh else [])
    if not paired:
        return {**result, **ranked[mode]}
    choice = choose(finalists, config, batch.get("tie"))
    if any(g["coverage"]["stop"] == "incomplete_search" for g in ranked.values()):
        choice = dict(recommendation=None, reason="Incomplete search. Finish both activities.")
    if not finalists:
        choice["reason"] = ", ".join(
            f"{name}: {group['coverage']['stop']}" for name, group in ranked.items())
    return dict(**result, pools=ranked, finalists=finalists, **choice)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--input")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--sources", type=int, metavar="ROUND")
    actions.add_argument("--explore", metavar="OUTPUT", help="Save a discovery snapshot before ranking")
    parser.add_argument("--fetch", action="store_true", help="Read public PR metadata during exploration or missing samples during ranking")
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    ws = Workspace.open(args.workspace)
    if args.sources is not None:
        print(json.dumps(exploration.sources(settings(ws), args.sources)))
        raise SystemExit
    if not args.input:
        parser.error("Supply --input")
    if args.explore:
        if ws.material(args.explore).exists():
            parser.error("Choose a fresh snapshot path")
        prior = {c["pr_url"].lower() for c in load_registry(ws)["cases"]}
        report = exploration.explore(ws, ws.read_json(args.input), settings(ws),
                                     datetime.now(timezone.utc), prior, args.fetch)
        ws.create_json(args.explore, report)
        print(json.dumps(dict(output=args.explore, queries=report["queries"])))
        raise SystemExit
    result = run(ws, ws.read_json(args.input), args.fetch)
    if not args.evidence:
        for group in result.get("pools", {"single": result}).values():
            for row in group["order"]:
                row.pop("evidence")
                row.pop("history_evidence")
    print(json.dumps(result, ensure_ascii=False, indent=2))
