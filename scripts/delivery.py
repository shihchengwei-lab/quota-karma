"""One GitHub write per recorded attempt. Recovery only reads and settles."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import re
import subprocess

import contact_limits
from workspace import registry_lock


def body(text):
    return text.replace("\r\n", "\n")


def body_digest(draft):
    return hashlib.sha256(draft.encode()).hexdigest()


def attempt(prepared, author, draft):
    if not author.strip() or not draft.strip():
        raise ValueError("Missing delivery identity")
    return dict(artifact_id=prepared, author=author.strip().casefold(),
                body_digest=body_digest(draft),
                started_at=datetime.now(timezone.utc).isoformat())


@contextmanager
def exclusive(ws, destination):
    # Separate from the brief registry lock. A concurrent reconciliation must
    # never declare a still-running POST absent. Unrelated threads remain free.
    key = hashlib.sha256(destination.casefold().encode()).hexdigest()
    folder = ws.path(".review-state/delivery-locks/" + key)
    folder.mkdir(parents=True, exist_ok=True)
    with registry_lock(folder):
        yield


def resolve(record, target, entries, *, draft, expected=None, title=None, legacy=False,
            not_sent=None, user_event=None):
    """A missing match is not proof of absence. Never select an ambiguous result."""
    if (not_sent is not None or user_event is not None) and not (
            not_sent and not_sent.strip() and user_event and user_event.strip()):
        raise ValueError("Supply evidence and explicit confirmation of non-delivery.")
    if not legacy and body_digest(draft) != record["body_digest"]:
        raise ValueError("Delivery record does not match the approved text")
    prefix = target + ("/" if title is not None else "#issuecomment-")
    matches = {}
    for entry in entries:
        if (entry.get("author") or "").casefold() != record["author"].casefold():
            continue
        text = body(entry.get("body") or "")
        if legacy:
            same = hashlib.sha256(json.dumps(text, ensure_ascii=True).encode()).hexdigest() == record["body_digest"]
        else:
            same = text == body(draft)
        if not same:
            continue
        url = entry["url"]
        if (not re.fullmatch(re.escape(prefix) + r"[1-9]\d*", url, re.I)
                or (title is not None and entry.get("title") != title)):
            raise ValueError("Delivery target or title mismatch. Do not resend.")
        matches[url.casefold()] = entry
    if not matches and not_sent and not expected:
        return dict(not_sent=True, evidence=not_sent.strip(), user_event=user_event.strip())
    if len(matches) != 1:
        raise ValueError("Delivery remains uncertain. Check GitHub and reconcile later. Do not resend.")
    item = next(iter(matches.values()))
    if not_sent or (expected and item["url"].casefold() != expected.casefold()):
        raise ValueError("Delivery evidence conflicts with the requested result. Do not resend.")
    return dict(posted=item["url"], at=item.get("created_at"))


def dispatch(ws, target, people, record, endpoint, payload, readback, settle):
    """The caller holds the destination lock and has persisted the approved attempt."""
    if body_digest(payload["body"]) != record["body_digest"]:
        raise ValueError("Attempt does not match the approved draft")
    try:
        contact_limits.check(ws, target, people, reserve=True)
    except Exception:
        settle(dict(not_sent=True, evidence="Contact check stopped before POST"))
        raise
    result = None
    try:
        result = subprocess.run(
            ["gh", "api", "--hostname", "github.com", "--method", "POST", endpoint, "--input", "-"],
            input=json.dumps(payload).encode(), capture_output=True, check=True, timeout=120)
        return finish(ws, target, readback(json.loads(result.stdout)), settle)
    except FileNotFoundError as exc:
        # A readback can fail this way too. Only a launch failure proves absence.
        if result is None:
            contact_limits.finish(ws, target)
            settle(dict(not_sent=True, evidence="GitHub CLI did not start"))
            raise ValueError("GitHub CLI did not start. Check installation before retrying.") from exc
        raise ValueError("Check GitHub and reconcile delivery. Do not resend.") from exc
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        raise ValueError("Check GitHub and reconcile delivery. Do not resend.") from exc


def finish(ws, target, decision, settle):
    """Finalize contacts first. Repeating this step after a local failure is safe."""
    contact_limits.finish(ws, target, decision.get("posted"), at=decision.get("at"))
    return settle(decision)
