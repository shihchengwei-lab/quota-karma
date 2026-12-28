"""GitHub issue reports use their own destination, reproduction and approval."""

import json
import re
import subprocess

import contact_limits
import disclosure
from finding_evidence import CAUTION, required_text
from github_pr import api
from publication import github_login
from repro_runner import for_comparison, verify
from review_policy import require_policy
from review_session import digest
from workspace import as_json, write_file


def _artifact(ws, report):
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
