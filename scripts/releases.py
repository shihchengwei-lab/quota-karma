"""Read stable release metadata and verify the local checkout supplied by Codex."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess

from review_registry import load_registry
from workspace import CORE, Workspace, as_json

CHECK_STATE = ".review-state/release-check.json"
INTERVAL = timedelta(days=7)


def version(tag: str) -> tuple[int, ...]:
    if not isinstance(tag, str) or not re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", tag):
        raise ValueError("Expected a stable release tag such as v0.1.0.")
    return tuple(map(int, tag[1:].split(".")))


def core_tag(path: Path | None = None) -> str:
    tag = "v" + ((path or CORE) / "VERSION").read_text(encoding="utf-8").strip()
    version(tag)
    return tag


def repository(name: str) -> str:
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/quota-karma", name):
        raise ValueError("Use the owner/quota-karma repository from the user's GitHub URL.")
    return name


def _output(*args: str) -> str:
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    if result.returncode:
        raise ValueError(f"{args[0]} could not verify the release. Check the source, tools and connectivity.")
    return result.stdout.decode("utf-8").strip()


def latest(repo: str) -> str:
    data = json.loads(_output("gh", "api", "--hostname", "github.com", f"repos/{repository(repo)}/releases/latest"))
    if not isinstance(data, dict) or data.get("draft") is not False or data.get("prerelease") is not False \
            or not data.get("published_at"):
        raise ValueError("No verified published stable release. Do not substitute a branch.")
    tag = data.get("tag_name")
    version(tag)
    expected = f"https://github.com/{repo}/releases/tag/{tag}"
    if str(data.get("html_url")).casefold() != expected.casefold():
        raise ValueError("Release source mismatch.")
    return tag


def verify_candidate(repo: str) -> dict:
    """The local clone must match both the published tag and its remote commit."""
    tag = core_tag()
    if CORE.name != tag or latest(repo) != tag:
        raise ValueError("Use a separate directory named for the latest stable tag.")
    commit = _output("gh", "api", "--hostname", "github.com", f"repos/{repo}/commits/{tag}", "--jq", ".sha")

    def git(*args):
        return _output("git", "--no-optional-locks", "-C", str(CORE), *args)

    if (not re.fullmatch("[0-9a-f]{40}", commit)
            or Path(git("rev-parse", "--show-toplevel")).resolve() != CORE
            or git("config", "--get", "remote.origin.url").removesuffix(".git").casefold()
            != f"https://github.com/{repo}".casefold()
            or git("rev-parse", "--abbrev-ref", "HEAD") != "HEAD"
            or git("rev-parse", "HEAD") != commit
            or git("rev-parse", f"refs/tags/{tag}^{{commit}}") != commit
            or git("status", "--porcelain", "--untracked-files=all", "--ignored")):
        raise ValueError("Expected a clean, detached clone of the release from its original repository.")
    return {"repository": repo, "tag": tag, "commit": commit,
            "verified_at": datetime.now(timezone.utc).isoformat()}


def installed(settings: dict) -> dict | None:
    if "release" not in settings:
        return None
    release = settings["release"]
    path = Path(settings["core_path"])
    if (not isinstance(release, dict) or not path.is_absolute() or path.resolve() != path
            or path.name != release.get("tag") or core_tag(path) != release.get("tag")
            or not re.fullmatch("[0-9a-f]{40}", str(release.get("commit", "")))):
        raise ValueError("The active release does not match the workspace settings.")
    repository(release.get("repository"))
    return release


def reviewing(data: dict) -> bool:
    return any(session["status"]["kind"] == "reviewing"
               for case in data["cases"] for session in case["review"].get("sessions", []))


def check_update(ws: Workspace, *, requested: bool = False, now: datetime | None = None) -> dict:
    """Remind only. Reserve a due attempt before I/O so parallel starts share a check."""
    release = installed(ws.settings)
    result = {"current": core_tag(), "workspace": str(ws.root)}
    if release is None:
        return dict(result, status="development")
    now = now or datetime.now(timezone.utc)
    with ws.locked():
        if reviewing(load_registry(ws)):
            return dict(result, status="deferred")
        if not requested:
            try:
                state = ws.read_json(CHECK_STATE) if ws.path(CHECK_STATE).is_file() else {}
                if state.get("current") == release["tag"]:
                    last = datetime.fromisoformat(state["attempted_at"])
                    status = state["status"]
                else:
                    # Installation and activation already verified the latest release.
                    last = datetime.fromisoformat(release["verified_at"])
                    status = "no_upgrade"
                if last <= now < last + INTERVAL:
                    return dict(result, status="not_due", last_check=status, next_check=(last + INTERVAL).isoformat())
            except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
                pass  # An unreadable cache is not evidence of a successful check.
        attempt = {"current": release["tag"], "attempted_at": now.isoformat(), "status": "unverified"}
        ws.replace_generated(CHECK_STATE, as_json(attempt))
    try:
        tag = latest(release["repository"])
    except (OSError, ValueError, subprocess.SubprocessError):
        return dict(result, status="unverified")
    with ws.locked():
        if reviewing(load_registry(ws)) or ws.read_json(CHECK_STATE) != attempt:
            return dict(result, status="deferred")
        status = "available" if version(tag) > version(release["tag"]) else "no_upgrade"
        ws.replace_generated(CHECK_STATE, as_json(dict(attempt, status=status, latest=tag)))
    return dict(result, status=status, latest=tag, repository=release["repository"])
