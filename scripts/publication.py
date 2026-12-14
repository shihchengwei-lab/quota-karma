"""One human decision per exact message. Keep uncertain delivery pending."""

import hashlib
import re
import subprocess

from check_review_report import replay_report
from github_pr import PullRequest
from review_session import digest
from selection import require_eligible


def send_comment(pr_url, draft):
    result = subprocess.run(["gh", "pr", "comment", pr_url, "--body-file", "-"],
                            input=draft.encode("utf-8"), capture_output=True, timeout=120)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "GitHub did not confirm delivery")
    url = result.stdout.decode("utf-8").strip()
    prefix = pr_url + "#issuecomment-"
    if not url.startswith(prefix) or not url[len(prefix):].isdigit():
        raise ValueError("Missing GitHub comment URL")
    return url


def github_login():
    result = subprocess.run(["gh", "api", "--hostname", "github.com", "user", "--jq", ".login"], capture_output=True, timeout=30)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "Unable to verify the GitHub user")
    login = result.stdout.decode("utf-8").strip()
    if not login:
        raise ValueError("Missing GitHub login")
    return login


def _body(text):
    return text.replace("\r\n", "\n")


def _snapshot(pr, session, draft):
    snapshot = pr.snapshot()
    require_eligible(snapshot)
    if (snapshot["head"], snapshot["base"]) != (session["head"], session["base"]):
        raise ValueError("The PR revisions have changed. Recheck the review.")
    if any(_body(d.get("body") or "") == _body(draft) for d in snapshot["discussion"].values()):
        raise ValueError("An identical comment is already present.")
    return snapshot


def prepare(store, url, finding, report):
    session = store.active(url)
    store.check_preparation(url, finding, report)
    replay = replay_report(report, url, session, store.workspace)
    draft = report["comment"]["draft"]
    pr = PullRequest(url)
    snapshot = _snapshot(pr, session, draft)
    if digest(snapshot) != report["discussion_digest"]:
        raise ValueError("Discussion changed since duplicate checking. Review the changes first.")
    artifact = store.prepare(pr.url, finding, report=report, draft=draft,
                             snapshot=snapshot, replay=replay)
    return {"prepared_id": artifact["id"], "destination": pr.url, "draft": draft,
            "evidence": {key: report[key] for key in ("trigger", "usage_evidence", "impact",
                                                       "attribution_basis", "why_comment")},
            "approved": False}


def preflight(store, url, finding):
    artifact = store.approved_artifact(url, finding)
    session = store.active(url)
    report = artifact["report"]
    if (artifact["draft"] != report["comment"]["draft"]
            or digest({k: v for k, v in artifact.items() if k != "id"}) != artifact["id"]):
        raise ValueError("The approved artifact has changed.")
    replay = replay_report(report, url, session, store.workspace)
    if replay != artifact["replay"]:
        raise ValueError("Replay changed. Prepare and approve again.")
    snapshot = _snapshot(PullRequest(url), session, artifact["draft"])
    if snapshot != artifact["snapshot"]:
        raise ValueError("The PR discussion or context has changed. Prepare and approve again.")
    return artifact


def reconcile(store, url, *, expected_url=None):
    pr = PullRequest(url)
    _, finding = store.pending_publication(pr.url)
    state = finding["state"]
    attempt = state["attempt"]
    matches = []
    for key, item in pr.discussion().items():
        if not key.startswith("comment:") or (item.get("author") or "").casefold() != attempt["author"]:
            continue
        body = _body(item.get("body") or "")
        if state["kind"] == "legacy_publication_unknown":
            same = digest(body) == attempt["body_digest"]
        else:
            draft = state["artifact"]["draft"]
            same = (hashlib.sha256(draft.encode()).hexdigest() == attempt["body_digest"]
                    and body == _body(draft))
        if same and item.get("url") and (expected_url is None or item["url"] == expected_url):
            matches.append(item["url"])
    if len(matches) != 1:
        raise ValueError("Delivery remains uncertain. Reconcile later without resending.")
    publication = store.confirm_publish(pr.url, finding["id"], matches[0])
    return {"posted": publication["url"]}


def record_comment(store, url, comment_url, discussion, finding_ids, *, close):
    """Verify the selected message against GitHub. This path never sends anything."""
    if not re.fullmatch("[0-9a-f]{64}", discussion):
        raise ValueError("Expected a saved discussion digest.")
    saved = store.workspace.read_json(f".review-state/discussions/{discussion}.json")
    snapshot = saved["snapshot"]
    if saved["pr"] != url or digest(snapshot) != discussion:
        raise ValueError("Discussion does not match this PR or has changed.")
    matches = [(key, item) for key, item in snapshot["discussion"].items()
               if (item.get("url") or "").casefold() == comment_url.casefold()]
    if len(matches) != 1:
        raise ValueError("Select one comment from the saved discussion.")
    key, selected = matches[0]
    fresh = PullRequest(url).discussion().get(key)
    author = github_login().casefold()
    body = _body(selected.get("body") or "")
    if (not fresh or not body.strip() or not author
            or (selected.get("author") or "").casefold() != author
            or (fresh.get("author") or "").casefold() != author
            or (fresh.get("url") or "").casefold() != comment_url.casefold()
            or _body(fresh.get("body") or "") != body):
        raise ValueError("Comment missing, edited or written by another account. Refresh the discussion.")
    return store.record_manual_comment(
        url, comment_url.casefold(), author=author, body_digest=digest(body),
        discussion_digest=discussion, finding_ids=finding_ids, close=close,
    )


def publish(store, url, finding):
    artifact = preflight(store, url, finding)
    pr = PullRequest(url)
    store.begin_publish(pr.url, finding, snapshot=artifact["snapshot"], author=github_login())
    try:
        target = send_comment(pr.url, artifact["draft"])
        return reconcile(store, pr.url, expected_url=target)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError("Check the case and reconcile delivery. Do not resend.") from exc
