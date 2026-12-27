"""Carry checked candidate observations into one review, independently of approval."""

from compact_output import discussion_summary, index, save_discussion, saved_result, result_path
from finding_evidence import required_text
from review_session import digest, session_id
from selection import require_eligible


def save(ws, record):
    identity = digest(record)
    ws.create_json(result_path("selection", identity), record)
    return identity


def observe(ws, pr, meta, screen_id, facts):
    """Collect files and discussion against the same starting metadata."""
    entries = pr._changed_file_entries(meta)
    files = pr.changed_files_from_entries(entries)
    base, head = meta["base"]["sha"], meta["head"]["sha"]
    session_id(pr.url, base, head, files)  # Same complete, unique paths required by review startup.
    versions = {}
    for item, entry in zip(files, entries):
        if item["status"] == "renamed":
            required_text(item, "previous_filename")
        change = {k: entry.get(k) for k in ("sha", "patch", "additions", "deletions")}
        # Missing file or patch evidence cannot establish equivalence across revisions.
        if not change["sha"]:
            change["head"] = head
        if not change["patch"]:
            change["base"] = base
        versions[item["path"]] = {**item, "version": digest(change)}

    snapshot = pr.snapshot(before=meta)
    if (snapshot["base"], snapshot["head"]) != (base, head):
        raise ValueError("PR changed while collecting selection evidence.")
    discussion = save_discussion(ws, pr.url, snapshot)
    record = {"pr": pr.url, "screen_id": screen_id, "author": meta["user"]["login"],
              "discussion_digest": discussion, "files": versions, "facts": facts}
    return record, snapshot, files


def capture(ws, pr, screen_id, since):
    screen = saved_result(ws, "screen", screen_id, pr.url)
    if screen.get("valid") is not True:
        raise ValueError("Selection requires a passing screen for this PR.")
    previous = None
    if since is not None:
        previous = saved_result(ws, "discussion", since, pr.url)["snapshot"]
    meta = pr.metadata()
    require_eligible(meta)
    current = {"base": meta["base"]["sha"], "head": meta["head"]["sha"],
               "title": meta["title"], "description": meta["body"], "author": meta["user"]["login"]}
    if any(screen[k] != v for k, v in current.items()):
        raise ValueError("PR changed after screening. Refresh the affected evidence and screen again.")
    record, snapshot, files = observe(ws, pr, meta, screen_id, {})
    summary = discussion_summary(pr.url, record["discussion_digest"], snapshot, since, previous)
    return {**summary, "selection_id": save(ws, record), "files": files}


def sources(record, snapshot):
    """Separate the path inventory from individual file versions and discussion items."""
    files = record["files"]
    scope = {name: (item["status"], item.get("previous_filename")) for name, item in files.items()}
    return {**snapshot, "author": record["author"], "scope": scope, "files": files,
            **{"file:" + path: item for path, item in files.items()},
            **snapshot["discussion"], **snapshot["related"]}


def load(ws, url, identity):
    record = saved_result(ws, "selection", identity, url)
    if record["pr"] != url:
        raise ValueError("Selection evidence belongs to another PR.")
    snapshot = saved_result(ws, "discussion", record["discussion_digest"], url)["snapshot"]
    return record, snapshot


def record_facts(ws, url, args):
    """Only explicitly checked facts acquire new source versions."""
    record, snapshot = load(ws, url, args.selection)
    if ("changes_since" in record) != args.reviewed:
        raise ValueError("Use --reviewed only after checking the reported selection changes.")
    evidence = sources(record, snapshot)
    updates = args.fact or []
    drops = args.drop or []
    names = [entry[0] for entry in updates] + drops
    if (not names and not args.reviewed) or len(set(names)) != len(names):
        raise ValueError("Supply one update per named fact.")
    facts = record["facts"].copy()
    for name in drops:
        if name not in facts:
            raise ValueError("Unknown selection fact.")
        del facts[name]
    for entry in updates:
        if len(entry) < 3 or not all(value.strip() for value in entry):
            raise ValueError("Supply a name, verified fact and source keys.")
        name, text, *keys = entry
        if any(key not in evidence for key in keys):
            raise ValueError("Unknown source for this selection.")
        facts[name] = {"text": text, "sources": {k: digest(evidence[k]) for k in keys},
                       "checked_id": args.selection}
    record.pop("changes_since", None)
    return {"selection_id": save(ws, {**record, "facts": facts}), "updated": names}


def check(ws, pr, meta, identity):
    old, before = load(ws, pr.url, identity)
    # Comparing again must not silently acknowledge new evidence, such as a
    # follow-up contradicting a comment whose own text has not changed.
    if "changes_since" in old:
        identity = old["changes_since"]
        old, before = load(ws, pr.url, identity)
    current, snapshot, files = observe(ws, pr, meta, old["screen_id"], old["facts"])
    if old != current:
        current["changes_since"] = identity
    current_id = save(ws, current)
    latest = sources(current, snapshot)
    reused, recheck = {}, {}
    for name, fact in old["facts"].items():
        changed = [key for key, version in fact["sources"].items()
                   if key not in latest or digest(latest[key]) != version]
        if changed:
            recheck[name] = changed
        else:
            reused[name] = fact["text"]

    report = {"valid": identity == current_id and not recheck, "selection_id": identity, "current_id": current_id,
              "discussion_digest": current["discussion_digest"], "reused": reused, "recheck": recheck}
    if identity != current_id:
        delta = discussion_summary(pr.url, current["discussion_digest"], snapshot,
                                   old["discussion_digest"], before)
        if old["author"] != current["author"]:
            delta["changed_fields"].append("author")
        delta["files"] = index(current["files"], old["files"], ("status", "previous_filename"))
        report["changes"] = delta
    return report, files
