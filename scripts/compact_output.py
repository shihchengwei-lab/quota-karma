"""Small views over complete, immutable private command results."""

from collections import Counter
import re

from review_identity import digest, normalize_pr_url


def configure(command):
    mode = command.add_mutually_exclusive_group()
    mode.add_argument("--compact", action="store_true", help="Save the full result and return a summary.")
    mode.add_argument("--read", metavar="ID", help="Read a saved result offline.")
    command.add_argument("--item", action="append", metavar="KEY",
                         help="With --read, return only this field or record. Repeatable.")


def result_path(action, identity):
    if not re.fullmatch("[0-9a-f]{64}", identity):
        raise ValueError("Expected a saved result ID.")
    if action == "discussion":
        return f".review-state/discussions/{identity}.json"
    return f"review-materials/{action}/{identity}.json"


def discussion_path(ws, url, identity, *, saving=False):
    # Identical PR metadata and empty threads can have the same digest. Preserve
    # the original file used for registration and keep other PRs separate.
    path = result_path("discussion", identity)
    scoped = f".review-state/discussions/pr-{digest([url, identity])}.json"
    if ws.path(scoped).exists():
        return scoped
    if saving and ws.path(path).exists() and ws.read_json(path)["pr"] != url:
        return scoped
    return path


def saved_result(ws, action, identity, url):
    if action == "discussion":
        path = discussion_path(ws, url, identity)
        if not ws.path(path).exists():
            raise ValueError("No saved discussion for this PR and digest.")
        saved = ws.read_json(path)
        if saved["pr"] != url or digest(saved["snapshot"]) != identity:
            raise ValueError("Discussion does not match this PR or has changed.")
        return {"discussion_digest": identity, "snapshot": saved["snapshot"]}
    saved = ws.read_json(result_path(action, identity))
    if digest(saved) != identity or (action == "screen" and saved["pr"] != url):
        raise ValueError("Saved result changed or belongs to another PR.")
    return saved


def read(ws, args):
    for name, value in vars(args).items():
        if name not in ("action", "workspace", "pr", "read", "item") and value is not None and value is not False:
            raise ValueError("Use --read separately from a fresh check.")
    url = normalize_pr_url(args.pr) if args.action != "plan" else None
    result = saved_result(ws, args.action, args.read, url)
    if not args.item:
        return {"saved": args.read, "result": result}

    fields = result.get("snapshot", result)
    sources = [fields]
    if args.action == "plan":
        sources.append(fields["commitments"])
    elif args.action == "discussion":
        sources.extend([fields["discussion"], fields["related"]])
    items = {}
    for key in args.item:
        for source in sources:
            if key in source:
                items[key] = source[key]
                break
        else:
            raise ValueError(f"No such item in this result: {key}")
    return {"saved": args.read, "items": items}


def selection(ws, args, result):
    if not args.compact:
        return result
    identity = digest(result)
    ws.create_json(result_path(args.action, identity), result)
    keys = ("candidate", "decision", "task", "pr", "valid", "author", "title", "base", "head",
            "reasons", "warnings", "demand_basis", "waiting_prs", "candidate_contact", "prior_review")
    summary = {"result_id": identity, **{k: result[k] for k in keys if k in result}}
    if "commitments" in result:
        summary["commitment_counts"] = {k: len(v) for k, v in result["commitments"].items()}
    if "project_contacts" in result:
        summary["project_counts"] = dict(Counter(row["state"] for row in result["project_contacts"]))
        summary["archived_count"] = len(result["archived_contacts"])
    if "description" in result:
        summary["description_chars"] = len(result["description"] or "")
    return summary


def index(entries, previous, fields):
    """Compare complete records before dropping long text or unchanged entries."""
    rows = {}
    for key, item in entries.items():
        if previous is not None and previous.get(key) == item:
            continue
        row = {k: item[k] for k in fields if item.get(k) is not None}
        if item.get("body"):
            text = " ".join(item["body"].split())
            row["excerpt"] = text if len(text) <= 96 else text[:96] + "…"
        if previous is not None:
            row["change"] = "changed" if key in previous else "added"
        rows[key] = row
    result = {"total": len(entries), "index": rows}
    if previous is not None:
        result["removed"] = sorted(previous.keys() - entries.keys())
    return result


def discussion(ws, args, pr):
    previous = None
    if args.since is not None:
        if not args.compact:
            raise ValueError("Use --since with --compact for a fresh comparison.")
        previous = saved_result(ws, "discussion", args.since, pr.url)["snapshot"]
    snapshot = pr.snapshot()
    identity = save_discussion(ws, pr.url, snapshot)
    if not args.compact:
        return {"discussion_digest": identity, "snapshot": snapshot}
    return discussion_summary(pr.url, identity, snapshot, args.since, previous)


def save_discussion(ws, url, snapshot):
    identity = digest(snapshot)
    path = discussion_path(ws, url, identity, saving=True)
    ws.create_json(path, {"pr": url, "snapshot": snapshot})
    return identity


def discussion_summary(url, identity, snapshot, since=None, previous=None):
    groups = {"discussion": ("author", "state", "path", "updated"),
              "related": ("title", "state", "merged", "references")}
    summary = {"discussion_digest": identity, "pr": url}
    summary.update({k: v for k, v in snapshot.items() if k not in groups and k != "description"})
    if previous is not None:
        summary["since"] = since
        summary["changed_fields"] = sorted(k for k in (snapshot.keys() | previous.keys()) - groups.keys()
                                           if snapshot.get(k) != previous.get(k))
    for name, fields in groups.items():
        before = previous[name] if previous is not None else None
        summary[name] = index(snapshot[name], before, fields)
    return summary
