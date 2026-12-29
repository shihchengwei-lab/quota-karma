"""GitHub issue reports use their own destination, reproduction and approval."""

import json
import re
import subprocess
from uuid import uuid4

import contact_limits
import disclosure
import feedback
from finding_evidence import CAUTION, required_text
from github_pr import api
from publication import github_login
from repro_runner import for_comparison, verify
from review_policy import require_policy
from review_session import digest, file_sha256
from workspace import as_json, write_file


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
    artifact = ws.read_json(f".review-state/issues/{prepared}.json")
    if digest(artifact) != prepared or digest(artifact["report"]) != digest(report):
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
    # Exclusive creation also prevents blind retries after a timeout.
    key = digest([repo.casefold(), title, body])
    attempt = f".review-state/issues/{key}.attempt.json"
    target = f"https://github.com/{repo}/issues/new/{key}"
    if contact_limits.policy(ws):
        people = contact_limits.recipients(body, report.get("recipient"), title=title)
        contact_limits.check(ws, target, people, reserve=True)
    try:
        write_file(ws.path(attempt), as_json({"prepared": prepared, "author": login, "approval": user_event}))
    except Exception:
        contact_limits.finish(ws, target)
        raise
    try:
        disclosure.check(body, "issue", True, report["policy"])
        response = subprocess.run(
            ["gh", "api", "--hostname", "github.com", "--method", "POST", root + "/issues", "--input", "-"],
            input=json.dumps({"title": title, "body": body}).encode(), capture_output=True, check=True, timeout=120)
        number = int(json.loads(response.stdout)["number"])
        posted = api(f"{root}/issues/{number}")
        url = f"https://github.com/{repo}/issues/{number}"
        if ("pull_request" in posted or posted["html_url"].casefold() != url.casefold()
                or posted["user"]["login"].casefold() != login.casefold() or posted["title"] != title
                or posted["body"].replace("\r\n", "\n") != body):
            raise ValueError("Issue readback mismatch")
        ws.create_json(f".review-state/issues/{key}.receipt.json", {"posted": url, "prepared": prepared})
        contact_limits.finish(ws, target, url, at=posted.get("created_at"))
        return {"posted": url}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Check the issue on GitHub before proceeding. Do not resend.") from exc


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
    folder = ".review-state/issue-comments"
    artifact = ws.read_json(f"{folder}/{prepared}.json")
    if digest(artifact) != prepared or digest(report) != digest(artifact["report"]):
        raise ValueError("Approved issue comment changed")
    if digest(_comment_artifact(ws, report)) != prepared:
        raise ValueError("Issue, discussion, account or evidence changed. Recheck before sending.")
    url, draft = report["issue"], report["draft"]
    login = artifact["author"]
    endpoint = artifact["endpoint"]
    key = uuid4().hex
    attempt = f"{folder}/{key}.attempt.json"
    receipt = f"{folder}/{key}.receipt.json"
    with ws.locked():
        for path in ws.path(folder).glob("*.attempt.json"):
            prior = ws.read_json(path)
            if prior["issue"] != url:
                continue
            result = path.with_name(path.name.replace(".attempt.json", ".receipt.json"))
            if not result.exists():
                raise ValueError("Uncertain delivery. Check GitHub and do not resend.")
            if prior["body_digest"] == digest(draft) and ws.read_json(result).get("posted"):
                raise ValueError("Comment already delivered. Do not resend.")
        write_file(ws.path(attempt), as_json(dict(issue=url, prepared=prepared, author=login,
                                                  body_digest=digest(draft), approval=user_event)))
    try:
        contact_limits.check(ws, url, artifact["people"], reserve=True)
    except Exception:
        ws.create_json(receipt, {"not_sent": True, "prepared": prepared})
        raise
    try:
        disclosure.check(draft, "issue", True, report["policy"])
        response = subprocess.run(
            ["gh", "api", "--hostname", "github.com", "--method", "POST", endpoint + "/comments", "--input", "-"],
            input=json.dumps({"body": draft}).encode(), capture_output=True, check=True, timeout=120)
        number = int(json.loads(response.stdout)["id"])
        posted = api(endpoint.rsplit("/", 1)[0] + f"/comments/{number}")
        link = f"{url}#issuecomment-{number}"
        if (posted["html_url"] != link or posted["user"]["login"].casefold() != login.casefold()
                or posted["body"].replace("\r\n", "\n") != draft):
            raise ValueError("Comment readback mismatch")
        contact_limits.finish(ws, url, link, at=posted["created_at"])
        ws.create_json(receipt, dict(posted=link, prepared=prepared))
        return {"posted": link}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Check GitHub before proceeding. Do not resend.") from exc
