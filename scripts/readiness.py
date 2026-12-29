"""Bounded prerequisite probes and a disposable review. Never start a model or post."""

from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from arc9_bridge import settings as arc9_settings, skill_path
from materials_contract import materials_sha256
from releases import core_tag
from repro_runner import docker_command
from review_cases import check_views, initialize
from review_registry import load_registry
from review_session import ReviewStore
from workspace import CORE, Workspace


def defaults() -> dict[str, str]:
    home = Path.home()
    if sys.platform == "darwin":
        share = home / "Library" / "Application Support"
    elif sys.platform == "linux" and Path(os.getenv("XDG_DATA_HOME", "")).is_absolute():
        share = Path(os.environ["XDG_DATA_HOME"])
    else:
        share = home / ".local" / "share"
    return {"core_home": str(share / "quota-karma"), "workspace": str(home / "Documents" / "Quota Karma")}


def _probe(*command: str) -> bool:
    # In particular, never copy account details or errors from the CLI into a report.
    try:
        return subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=12).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _arc9_compatible(skill: Path, scratch: Path) -> bool:
    """Exercise only the installed skill's local material conversion, on synthetic text."""
    if not all((skill / name).is_file() for name in
               ("SKILL.md", "scripts/run_review.py", "references/review.md", "references/output.md")):
        return False
    sample = {"scope": ["example.txt"], "files": {"example.txt": "caf\u00e9\n"}, "text": "Local check"}
    script = (
        "import json, runpy, sys\n"
        "runner = runpy.run_path(sys.argv[1])\n"
        "if not callable(runner.get('review')): sys.exit(1)\n"
        "_, snapshot = runner['review_materials'](json.load(sys.stdin))\n"
        "print(snapshot['materials_sha256'])\n"
    )
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", "-c", script, str(skill / "scripts/run_review.py")],
            input=json.dumps(sample).encode(), cwd=scratch, capture_output=True, timeout=10,
        )
        return result.returncode == 0 and result.stdout.strip() == materials_sha256(sample).encode()
    except (OSError, subprocess.SubprocessError):
        return False


def _exercise_core(scratch: Path) -> None:
    core_tag(CORE)
    for name in ("AGENTS.md", "WORKFLOW.md", "WORKFLOW-issue.md", "PR-comment-template.md",
                 "strategies/default.md", "strategies/high-leverage.md", "docs/setup.md"):
        if not (CORE / name).read_text(encoding="utf-8").strip():
            raise ValueError(f"Missing content in {name}")
    # This loads the complete review command and all its dependencies without running a review.
    if not _probe(sys.executable, "-B", "-X", "utf8", str(CORE / "scripts/pr_workflow.py"), "--help"):
        raise ValueError("Cannot load the review command.")
    ws = initialize(scratch / "Test caf\u00e9 \u6e2c\u8a66")
    pr = "https://github.com/example/project/pull/1"
    ReviewStore(ws).screen_out(pr, stage="screen", reason="Synthetic check", reviewed_at="2030-01-01")
    reopened = Workspace.open(ws.root)
    data = load_registry(reopened)
    if [case["pr_url"] for case in data["cases"]] != [pr] or check_views(reopened, data):
        raise ValueError("Cannot read back the local test case and lists.")


def doctor(arc9: Path | None = None) -> dict:
    """Report individual fixes. Missing tools are never installed here."""
    skill = skill_path(arc9)
    codex = os.environ.get("CODEX_APP_RUNTIME_CLI_PATH") or shutil.which("codex")
    checks = {}

    def record(name, ok, fix):
        checks[name] = {"ok": bool(ok)}
        if not ok:
            checks[name]["action"] = fix

    record("python", sys.version_info >= (3, 11), "Use Python 3.11 or newer.")
    record("git", _probe("git", "--version"), "Make Git available to Codex.")
    record("codex", codex and _probe(codex, "--version"),
           "Check that the Codex CLI runs on this operating system." if codex else "Locate the Codex CLI.")
    if checks["codex"]["ok"]:
        record("codex_account", _probe(codex, "login", "status"), "Check your sign-in with the Codex CLI.")
    record("github", _probe("gh", "--version"), "Make the GitHub CLI (gh) available to Codex.")
    if checks["github"]["ok"]:
        record("github_account", _probe("gh", "auth", "status", "--active", "--hostname", "github.com"),
               "Check connectivity and your active github.com account in the GitHub CLI.")
    record("docker", _probe(*docker_command(), "info", "--format", "{{.ServerVersion}}"),
           "Check the Docker CLI and running engine, including the default WSL distribution on Windows.")
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp).resolve()
        record("arc9_materials", _arc9_compatible(skill, scratch),
               "Locate the installed arc9 skill with --arc9 or check its materials interface separately.")
        if checks["arc9_materials"]["ok"]:
            try:
                arc9_settings(skill)
            except (OSError, ValueError, subprocess.SubprocessError):
                record("arc9_settings", False, "Check the installed arc9 runner and the explicit Codex model.")
            else:
                record("arc9_settings", True, "")
        try:
            _exercise_core(scratch)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            record("core", False, f"Check the core files and temporary directory. {exc}")
        else:
            record("core", True, "")
    return {"ready": all(check["ok"] for check in checks.values()), "os": platform.system(),
            "python": platform.python_version(), "checks": checks}
