"""Optional workspace-wide GitHub contact limits. All times are UTC."""
import json
import re
from datetime import datetime, timedelta, timezone

from adoption import instant
from disclosure import prose_lines
from workspace import as_json, write_file


def policy(ws):
    text = ws.strategy.read_text("utf-8-sig")
    blocks = re.findall(r"^```cooldown\n(.+?)\n```$", text, re.M | re.S)
    if "```cooldown" not in text:
        return None
    if len(blocks) != 1:
        raise ValueError("Expected one complete cooldown policy")
    rule = json.loads(blocks[0])
    for key in ("hours", "days", "limit"):
        if type(rule.get(key)) is not int or rule[key] <= 0:
            raise ValueError(f"Invalid cooldown {key}")
    return rule


def login(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9-]+", name):
        raise ValueError("Identify the GitHub recipient before checking cooldown")
    return name.casefold()


def thread(url):
    return url.split("#")[0].rstrip("/").casefold()


def load(ws, rule):
    rows = ws.read_json(rule["ledger"])
    if not isinstance(rows, list):
        raise ValueError("Expected a contact ledger")
    for event in rows:
        login(event["login"])
        instant(event["at"])
        if not event["target"] or event["kind"] not in ("initial", "reply", "invited", "pending"):
            raise ValueError("Invalid contact record")
        if not event.get("source"):
            raise ValueError("Contact records need evidence")
    return rows


def evaluate(rule, rows, recipient, target, now):
    """Use (now - window, now]. A reply never moves the original clock."""
    who = login(recipient)
    matches = [e for e in rows if login(e["login"]) == who and instant(e["at"]) <= now]
    if any(e["kind"] == "pending" for e in matches):
        return "pending", f"Reconcile uncertain contact with @{who} first."
    if any(thread(e["target"]) == thread(target) for e in matches):
        return "follow_up", None
    first = {}
    for event in matches:
        if event["kind"] == "initial":
            key = thread(event["target"])
            at = instant(event["at"])
            first[key] = min(first.get(key, at), at)
    times = sorted(first.values(), reverse=True)
    if times:
        until = times[0] + timedelta(hours=rule["hours"])
        if len(times) >= rule["limit"]:
            until = max(until, times[rule["limit"]-1] + timedelta(days=rule["days"]))
        if now < until:
            return "defer", f"Contact cooldown for @{who} until {until.isoformat()}."
    return "initial", None


def reason(ws, recipient, target, now=None):
    rule = policy(ws)
    if not rule:
        return None
    if not recipient:
        return "Identify the GitHub recipient before checking cooldown."
    return evaluate(rule, load(ws, rule), recipient, target, now or datetime.now(timezone.utc))[1]


# Inline delimiters must be complete runs of the same length. Unmatched
# backticks are prose and must not hide a later recipient.
_INLINE = re.compile(r"(?<![\\\x60])(\x60+)(?!\x60).*?(?<!\x60)\1(?!\x60)")
_MENTION = re.compile(r"(?<![\w@])@([a-zA-Z0-9-]+)\b")


def recipients(body, author=None, *, title=""):
    names = set(_MENTION.findall(title))
    for line in prose_lines(body):
        names.update(_MENTION.findall(_INLINE.sub(" ", line)))
    if author is not None:
        names.add(author)
    return sorted({login(name) for name in names})


def check(ws, target, people, *, reserve=False):
    """Refresh under the workspace lock. Reserve all recipients or none."""
    with ws.locked():
        rule = policy(ws)
        if not rule or not people:
            return
        rows = load(ws, rule)
        now = datetime.now(timezone.utc)
        changes = []
        for name in people:
            kind, error = evaluate(rule, rows, name, target, now)
            if error:
                raise ValueError(error)
            if reserve and kind == "initial":
                changes.append(dict(login=name, target=target, at=now.isoformat(),
                                    kind="pending", source=target))
        if changes:
            write_file(ws.path(rule["ledger"]), as_json(rows + changes), replace=True)


def finish(ws, target, source=None, *, at=None, people=()):
    """Confirm delivery, import an existing comment, or cancel before any POST."""
    if not policy(ws):
        return
    with ws.locked():
        rule = policy(ws)
        rows = load(ws, rule)
        kept = []
        changed = False
        for row in rows:
            if row["kind"] == "pending" and thread(row["target"]) == thread(target):
                changed = True
                if not source:
                    continue
                row.update(kind="initial", source=source, at=at or datetime.now(timezone.utc).isoformat(),
                           target=thread(source))
            kept.append(row)
        for name in people:
            if not any(login(r["login"]) == name and thread(r["target"]) == thread(target)
                       for r in kept):
                kept.append(dict(login=name, target=target, kind="initial", source=source,
                                 at=at or datetime.now(timezone.utc).isoformat()))
                changed = True
        if changed:
            write_file(ws.path(rule["ledger"]), as_json(kept), replace=True)
