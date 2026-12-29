"""One human decision per exact message. Keep uncertain delivery pending."""

import re
import subprocess
from copy import deepcopy

import contact_limits
import delivery
import disclosure
from case_views import pending_publications
from check_review_report import replay_report
from github_pr import PullRequest
from repro_runner import for_comparison
from review_policy import require_policy
from review_session import ReviewStore, digest
from selection import require_eligible


def github_login():
    result = subprocess.run(["gh", "api", "--hostname", "github.com", "user", "--jq", ".login"], capture_output=True, timeout=30)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "Unable to verify the GitHub user")
    login = result.stdout.decode("utf-8").strip()
    if not login:
        raise ValueError("Missing GitHub login")
    return login


def _snapshot(pr, session, draft):
    snapshot = pr.snapshot()
    require_eligible(snapshot)
    if (snapshot["head"], snapshot["base"]) != (session["head"], session["base"]):
        raise ValueError("The PR revisions have changed. Recheck the review.")
    if any(delivery.body(d.get("body") or "") == delivery.body(draft) for d in snapshot["discussion"].values()):
        raise ValueError("An identical comment is already present.")
    return snapshot


def prepare(store, url, ids, reports):
    reports = deepcopy(reports)
    session = store.active(url)
    if not ids or len(ids) != len(reports) or len(set(ids)) != len(ids):
        raise ValueError("Pair each distinct finding with one report")
    findings = [store.check_preparation(url, fid, report) for fid, report in zip(ids, reports)]
    if len(ids) > 1 and any(f["channel"] != "technical" for f in findings):
        raise ValueError("Only technical findings can share a draft")
    store.check_briefs(url, reports)
    for report in reports:
        comment = report["comment"]
        comment["draft"] = disclosure.render(comment["draft"], "pr", True, report["policy"])
    replays = [replay_report(report, url, session, store.workspace) for report in reports]
    if not all(receipt.get("verified") is True for receipt in replays):
        raise ValueError("Missing verified replay")
    draft = reports[0]["comment"]["draft"]
    pr = PullRequest(url)
    snapshot = _snapshot(pr, session, draft)
    if any(digest(snapshot) != report["discussion_digest"] for report in reports):
        raise ValueError("Discussion changed since duplicate checking. Review the changes first.")
    if findings[0]["channel"] == "technical":
        artifact = store.prepare_comment(pr.url, ids, reports, replays, snapshot)
    else:
        artifact = store.prepare(pr.url, ids[0], report=reports[0], draft=draft,
                                 snapshot=snapshot, replay=replays[0])
    evidence = [{key: report[key] for key in ("trigger", "usage_evidence", "impact",
                                              "attribution_basis", "why_comment")} for report in reports]
    return {"prepared_id": artifact["id"], "destination": pr.url, "draft": draft,
            "finding_ids": ids, "evidence": evidence[0] if len(ids) == 1 else evidence, "approved": False}


def preflight(store, url, finding):
    artifact = store.approved_artifact(url, finding)
    session = store.active(url)
    for report, receipt in store.approved_reports(url, finding):
        disclosure.check(artifact["draft"], "pr", True, report["policy"])
        if artifact["draft"] != report["comment"]["draft"]:
            raise ValueError("The approved artifact has changed.")
        replay = replay_report(report, url, session, store.workspace)
        expected = digest(receipt) if "report" in artifact else receipt["digest"]
        if digest(for_comparison(receipt, replay)) != expected:
            raise ValueError("Replay changed. Prepare and approve again.")
    snapshot = _snapshot(PullRequest(url), session, artifact["draft"])
    if digest(snapshot) != digest(artifact["snapshot"]):
        raise ValueError("The PR discussion or context has changed. Prepare and approve again.")
    if contact_limits.policy(store.workspace):
        people = contact_limits.recipients(artifact["draft"], PullRequest(url).metadata()["user"]["login"])
        contact_limits.check(store.workspace, url, people)
    return artifact


def _result(pr, state, *, expected=None, not_sent=None, user_event=None):
    entries = [item for key, item in pr.discussion().items() if key.startswith("comment:")]
    return delivery.resolve(state["attempt"], pr.url, entries, expected=expected,
                            draft=state.get("artifact", {}).get("draft"),
                            legacy=state["kind"] == "legacy_publication_unknown",
                            not_sent=not_sent, user_event=user_event)


def _settle(store, pr, finding, decision):
    if decision.get("not_sent"):
        store.confirm_not_sent(pr.url, finding, decision)
        return {"not_sent": True}
    result = store.confirm_publish(pr.url, finding, decision["posted"].casefold())
    return {"posted": result["url"]}


def reconcile(store, url, *, not_sent=None, user_event=None):
    pr = PullRequest(url)
    with delivery.exclusive(store.workspace, pr.url):
        # Re-read after acquiring the delivery lock, including after a concurrent send.
        store = ReviewStore(store.workspace)
        _, ids, state = store.pending_publication(pr.url)
        result = _result(pr, state, not_sent=not_sent, user_event=user_event)
        return delivery.finish(store.workspace, pr.url, result,
                               lambda decision: _settle(store, pr, ids[0], decision))


def record_comment(store, url, comment_url, discussion, finding_ids, *, close):
    """Verify the selected message against GitHub. This path never sends anything."""
    if pending_publications(store.case(url) or {}):
        raise ValueError("Reconcile the pending publication first")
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
    body = delivery.body(selected.get("body") or "")
    if (not fresh or not body.strip() or not author
            or (selected.get("author") or "").casefold() != author
            or (fresh.get("author") or "").casefold() != author
            or (fresh.get("url") or "").casefold() != comment_url.casefold()
            or delivery.body(fresh.get("body") or "") != body):
        raise ValueError("Comment missing, edited or written by another account. Refresh the discussion.")
    if contact_limits.policy(store.workspace):
        recipient = PullRequest(url).metadata()["user"]["login"]
        contact_limits.finish(store.workspace, url, comment_url, at=fresh.get("updated"),
                              people=contact_limits.recipients(body, recipient))
    return store.record_manual_comment(
        url, comment_url.casefold(), author=author, body_digest=digest(body),
        discussion_digest=discussion, finding_ids=finding_ids, close=close,
    )


def publish(store, url, finding):
    """The only PR write. Take the destination and bytes from the approved review."""
    checked = preflight(store, url, finding)
    pr = PullRequest(url)
    artifact = store.approved_artifact(pr.url, finding)
    policy = disclosure.check_artifact(artifact)
    require_policy(policy, public=True)
    if digest(checked) != digest(artifact):
        raise ValueError("Approval changed during preflight. Prepare and approve again.")
    author = github_login()
    people = []
    if contact_limits.policy(store.workspace):
        people = contact_limits.recipients(artifact["draft"], pr.metadata()["user"]["login"])
    with delivery.exclusive(store.workspace, pr.url):
        attempt = store.begin_publish(pr.url, finding, snapshot=artifact["snapshot"], author=author)
        if attempt["artifact_id"] != artifact["id"]:
            raise ValueError("Recorded attempt does not match the approved comment")

        def readback(response):
            target = response["html_url"]
            if not target:
                raise ValueError("Missing GitHub comment URL")
            return _result(pr, store.pending_publication(pr.url)[2], expected=target)

        return delivery.dispatch(store.workspace, pr.url, people, attempt, pr.issue + "/comments",
                                 {"body": artifact["draft"]}, readback,
                                 lambda decision: _settle(store, pr, finding, decision))
