"""GitHub issue reports use their own destination, reproduction and approval."""

import re

import contact_limits
import disclosure
import feedback
from finding_evidence import CAUTION, required_text
from github_pr import api
from publication import github_login
from repro_runner import for_comparison, verify
from review_policy import require_policy
from review_session import digest, file_sha256
from issue_delivery import IssueDelivery


def _artifact(ws, report):
    feedback.brief(ws, report, "issue")
    repo = required_text(report, "repository")
    if not re.fullmatch(r"[\w-]+/[\w.-]+", repo, re.ASCII) or repo.split("/")[1] in (".", ".."):
        raise ValueError("Expected owner/repository.")
    require_policy(report.get("policy"), public=True)
    title = required_text(report, "title")
    body = required_text(report, "body")
    if report.get("security") != "non_security" or CAUTION.search(title + "\n" + body):
        raise ValueError("Stop public handling and check the private reporting route.")
    required_text(report, "duplicate_check")
    draft = disclosure.render(body, "issue", True, report["policy"])
    replay = verify(report, scratch=ws.path(".review-state"))
    if replay.get("verified") is not True:
        raise ValueError("A separate issue needs a verified reproduction.")
    return {"report": report, "draft": draft, "replay": replay}


def prepare(ws, report):
    artifact = _artifact(ws, report)
    repo, title, draft = report["repository"], report["title"], artifact["draft"]
    key = digest(artifact)
    ws.create_json(f".review-state/issues/{key}.json", artifact)
    return {"destination": f"https://github.com/{repo}/issues", "prepared_id": key,
            "title": title, "draft": draft, "approved": False}


def publish(ws, report, prepared, user_event):
    if not user_event.strip() or not re.fullmatch("[0-9a-f]{64}", prepared):
        raise ValueError("Explicit approval of the displayed issue is required.")
    message = IssueDelivery(ws, prepared, comment=False)
    artifact = message.artifact
    if digest(artifact["report"]) != digest(report):
        raise ValueError("Issue changed. Prepare and approve again.")
    body = artifact["draft"]
    disclosure.check(body, "issue", True, report["policy"])
    fresh = _artifact(ws, report)
    comparison = for_comparison(artifact["replay"], fresh["replay"])
    if digest({**fresh, "replay": comparison}) != prepared:
        raise ValueError("Replay changed. Prepare and approve again.")
    repo, title = report["repository"], report["title"]
    root = "repos/" + repo
    if api(root + "/commits/HEAD")["sha"] != report["head_commit"]:
        raise ValueError("The default branch changed. Recheck the issue.")
    login = github_login()
    people = (contact_limits.recipients(body, report.get("recipient"), title=title)
              if contact_limits.policy(ws) else [])
    return message.publish(api, login, user_event, people)


def _comment_artifact(ws, report):
    feedback.brief(ws, report, "issue")
    url = required_text(report, "issue")
    target = re.fullmatch(r"https://github\.com/([\w-]+/[\w.-]+)/issues/([1-9]\d*)", url, re.ASCII)
    if not target or target[1].split("/")[1] in (".", ".."):
        raise ValueError("Expected a GitHub issue URL")
    policy = report["policy"]
    require_policy(policy, public=True)
    draft = required_text(report, "draft")
    evidence = report["evidence"]
    if (policy.get("compatibility") != "compatible" or report.get("kind") != "issue"
            or evidence.get("kind") != "tested" or report.get("security") != "non_security"
            or CAUTION.search(draft)):
        raise ValueError("Check compatibility, tested evidence and public reporting scope")
    required_text(evidence, "basis")
    required_text(report, "duplicate_check")
    disclosure.check(draft, "issue", True, policy)
    if draft != disclosure.render(required_text(report, "body"), "issue", True, policy):
        raise ValueError("The draft differs from the report")
    files = evidence.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("Supply the tested evidence files")
    hashes = {name: file_sha256(ws.material(name)) for name in files}
    login = github_login()
    root = "repos/" + target[1]
    endpoint = root + "/issues/" + target[2]
    if api(root + "/commits/HEAD")["sha"] != required_text(report, "head_commit"):
        raise ValueError("The default branch changed. Recheck the issue.")
    issue = api(endpoint)
    if ("pull_request" in issue or issue["html_url"] != url or issue["state"] != "open"
            or issue["locked"] or issue["assignees"]):
        raise ValueError("Expected an open, unlocked, unassigned issue, not a PR")
    comments = api(endpoint + "/comments?per_page=100", pages=True)
    if issue["comments"] != len(comments) or any(
            (x.get("body") or "").replace("\r\n", "\n").strip() == draft for x in comments):
        raise ValueError("Incomplete discussion or duplicate comment")
    timeline = api(endpoint + "/timeline?per_page=100", pages=True)
    links = [e for e in timeline if e["event"] in ("connected", "cross-referenced", "assigned")]
    snapshot = {k: issue[k] for k in ("title", "body", "updated_at", "node_id")}
    snapshot["author"] = issue["user"]["login"]
    snapshot["comments"] = [[x["html_url"], x["updated_at"], x["body"]] for x in comments]
    snapshot["links"] = [[x["event"], x.get("created_at"), x.get("source", {}).get("issue", {}).get("html_url")]
                         for x in links]
    people = contact_limits.recipients(draft, snapshot["author"])
    people = [name for name in people if name != login.casefold()]
    contact_limits.check(ws, url, people)
    return dict(report=report, snapshot=snapshot, endpoint=endpoint, author=login, people=people, evidence=hashes)


def prepare_comment(ws, report):
    artifact = _comment_artifact(ws, report)
    key = digest(artifact)
    ws.create_json(f".review-state/issue-comments/{key}.json", artifact)
    return dict(prepared_id=key, destination=report["issue"], draft=report["draft"],
                author=artifact["author"], snapshot=artifact["snapshot"], approved=False)


def publish_comment(ws, report, prepared, user_event):
    if not user_event.strip() or not re.fullmatch("[0-9a-f]{64}", prepared):
        raise ValueError("Explicit approval of the displayed comment is required")
    message = IssueDelivery(ws, prepared, comment=True)
    artifact = message.artifact
    if digest(report) != digest(artifact["report"]):
        raise ValueError("Approved issue comment changed")
    if digest(_comment_artifact(ws, report)) != prepared:
        raise ValueError("Issue, discussion, account or evidence changed. Recheck before sending.")
    return message.publish(api, artifact["author"], user_event, artifact["people"])


def reconcile(ws, prepared, *, comment, not_sent=None, user_event=None):
    return IssueDelivery(ws, prepared, comment=comment).reconcile(
        api, not_sent=not_sent, user_event=user_event)
