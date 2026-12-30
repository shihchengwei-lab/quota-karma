"""Discovery order and accounting. A queued candidate never authorizes a review."""
from collections import Counter, defaultdict, deque

from batch_pr import probe
from selection import Preferences, within_age
from workload import target


def sources(config, turn):
    """Rotate optional private source groups without assigning activity quotas."""
    if type(turn) is not int or turn < 0:
        raise ValueError("Expected a nonnegative round")
    selected = []
    for group in config.get("rotation", []):
        if not isinstance(group, list) or not group:
            raise ValueError("Expected nonempty groups of repositories")
        project = group[turn % len(group)].lower()
        target("https://github.com/" + project + "/issues/1")
        if project.split("/")[0] not in config["exclude"]:
            selected.append(project)
    return list(dict.fromkeys(selected))


def interleave(rows):
    """Take one per owner and rotate repositories within each owner."""
    groups = defaultdict(lambda: defaultdict(deque))
    for row in rows:
        project = row["project"]
        groups[project.split("/")[0]][project].append(row)
    owners = deque(deque(projects.values()) for projects in groups.values())
    while owners:
        projects = owners.popleft()
        project = projects.popleft()
        yield project.popleft()
        if project:
            projects.append(project)
        if projects:
            owners.append(projects)


def diversify(rows):
    # Prefer requests for help among equally represented authors.
    authors = Counter()
    rounds = defaultdict(list)
    for row in rows:
        login = row["author"].casefold()
        rounds[authors[login]].append(row)
        authors[login] += 1
    for group in rounds.values():
        yield from group


def queue(items, mode, config, viewer, now, preferences, prior=(), visited=()):
    seen, rejected, buckets = set(), [], defaultdict(list)
    for index, item in enumerate(items, 1):
        url = item["url"]
        (root, number), kind = target(url)
        project = root.split("github.com/")[1]
        author = (item.get("author") or {}).get("login", "")
        row = dict(index=index, url=url, project=project, author=author, stage="search",
                   updated=item.get("updatedAt"))
        if mode == "submit":
            row["createdAt"] = item.get("createdAt")
        reason = None
        if kind != ("pull" if mode == "review" else "issues"):
            raise ValueError("Search returned the wrong activity")
        if (root, number) in seen:
            reason = "duplicate"
        elif project.split("/")[0] in config["exclude"]:
            reason = "excluded project"
        elif mode == "review":
            if url.lower() in prior:
                reason = "existing case"
            elif author.lower() == viewer.lower():
                reason = "own PR"
            elif not within_age(item["createdAt"], now, preferences):
                reason = "outside age range"
        elif item.get("assignees"):
            reason = "assigned"
        seen.add((root, number))
        if reason:
            rejected.append(dict(row, status="excluded", reason=reason))
            continue
        labels = {label["name"].casefold() for label in item.get("labels", [])}
        wanted = mode == "submit" and bool(labels.intersection(config.get("demand_labels", [])))
        if not author:
            rejected.append(dict(row, status="unknown", reason="missing author"))
            continue
        row.update(status="pending", reason="check demand and ownership" if mode == "submit"
                   else "check author association and reviews", demand_signal=wanted)
        repeat = bool(row["updated"] and (url, row["updated"]) in visited)
        buckets[repeat, not wanted].append(row)
    ordered = []
    for repeat in (False, True):
        by_demand = (row for ordinary in (False, True)
                     for row in interleave(buckets[repeat, ordinary]))
        ordered.extend(diversify(by_demand))
    return ordered, rejected


def explore(ws, manifest, config, now, prior, fetch=False):
    prefs = Preferences(**manifest.get("preferences", {}))
    result = dict(as_of=now.isoformat(), viewer=manifest["viewer"], queries=0, pools={})
    if "round" in manifest:
        result["round"] = manifest["round"]
        result["sources"] = sources(config, manifest["round"])
    if not manifest["pools"]:
        raise ValueError("Supply at least one search")
    for mode, spec in manifest["pools"].items():
        if mode not in ("review", "submit") or not spec.get("inputs"):
            raise ValueError("Supply successful search files for each activity")
        items = []
        for path in spec["inputs"]:
            batch = ws.read_json(path)
            if not isinstance(batch, list):
                raise ValueError("Expected complete search arrays")
            items.extend(batch)
        visited = set()
        if spec.get("previous"):
            previous = ws.read_json(spec["previous"])["pools"][mode]["rows"]
            visited = {(r["url"], r["updated"]) for r in previous
                       if r["status"] == "pending" or (r["stage"] == "metadata" and r["status"] == "excluded")}
        rows, rejected = queue(items, mode, config, manifest["viewer"], now, prefs, prior, visited)
        limit = spec.get("limit", config.get("candidate_limits", {}).get(mode, len(rows)))
        if type(limit) is not int or limit < 0:
            raise ValueError("Use a nonnegative candidate limit")
        for row in rows[limit:]:
            row.update(status="budget", reason="outside candidate budget")
        if (mode == "review" and fetch and "limit" not in spec
                and mode not in config.get("candidate_limits", {})):
            raise ValueError("Bound the metadata fetch with a candidate limit")
        if mode == "review" and fetch:
            result["queries"] += probe(rows[:limit], prefs)
        result["pools"][mode] = dict(inputs=spec["inputs"], limit=limit,
                                     incomplete=spec.get("complete") is not True,
                                     counts=dict(Counter(r["status"] for r in rows + rejected)),
                                     total=len(items), rows=rows + rejected)
    return result


def coverage(ws, pool, activity, viewer, skipped):
    path = pool.get("exploration")
    if not path:
        return dict(stop="coverage_unknown")
    report = ws.read_json(path)
    if report["viewer"] != viewer:
        raise ValueError("Wrong exploration viewer")
    data = report["pools"][activity]
    rows = data["rows"]
    if sorted(r["index"] for r in rows) != list(range(1, data["total"] + 1)):
        raise ValueError("Incomplete exploration rows")
    available = {r["url"]: r for r in rows if r["status"] in ("pending", "unknown")}
    statuses = {"pending", "unknown", "excluded", "budget"}
    if any(row["status"] not in statuses for row in rows):
        raise ValueError("Invalid exploration status")
    decisions = {}
    for entry in pool.get("checks", []):
        url = entry["url"]
        if url in decisions or url not in available:
            raise ValueError("Unexpected or repeated decision")
        stage = entry["stage"]
        if stage not in ("demand", "prior", "eligibility", "policy", "capacity", "contact",
                         "discussion", "value", "deferred"):
            raise ValueError("Unknown check stage")
        if not all(isinstance(entry.get(k), str) and entry[k].strip() for k in ("reason", "source")):
            raise ValueError("Record a reason and source")
        decisions[url] = entry
    dropped = {r[0]: r[1:] for r in skipped}
    for item in pool["items"]:
        url = item["candidate"]
        if url not in available or url in decisions:
            raise ValueError("Candidate was not queued or already decided")
        decisions[url] = dict(url=url, stage="ranking" if url not in dropped else "screen",
                              reason=dropped.get(url, "ranked"))
    counts = Counter()
    for row in rows:
        decision = decisions.get(row["url"]) if row["status"] in ("pending", "unknown") else None
        counts[decision["stage"] if decision else row["status"]] += 1
    reasons = Counter((r["stage"], r["reason"]) for r in rows if r["status"] == "excluded")
    if data["incomplete"]:
        stop = "incomplete_search"
    elif counts["unknown"] or counts["deferred"] or any(
            why[0] in ("defer", "clarify") for why in dropped.values()):
        stop = "missing_evidence"
    elif counts["pending"]:
        stop = "continue"
    elif counts["budget"]:
        stop = "budget_reached"
    elif counts["ranking"]:
        stop = "ranked"
    elif counts["value"]:
        stop = "no_added_value"
    else:
        stop = "scope_exhausted"
    return dict(stop=stop, counts=dict(counts), total=len(rows), exploration=path,
                eliminations=[dict(stage=k, reason=v, count=n) for (k, v), n in reasons.items()],
                decisions=list(decisions.values()))
