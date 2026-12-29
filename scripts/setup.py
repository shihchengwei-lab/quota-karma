"""Set up Quota Karma or activate a stable release already retrieved by Codex."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

if sys.version_info < (3, 11):
    raise SystemExit("Quota Karma setup requires Python 3.11 or newer.")
if __name__ == "__main__":
    # The release check includes untracked and ignored files in the tagged clone.
    sys.dont_write_bytecode = True

from migration import activate, recover, update_source
from readiness import defaults, doctor
from releases import check_update, core_tag, repository, verify_candidate
from review_cases import check_views, initialize
from review_registry import load_registry
from workspace import CORE, SETTINGS, Workspace, inside, read_settings, separate_root


def run(args) -> dict:
    if args.action == "paths":
        return defaults()
    if args.action == "doctor":
        return doctor(args.arc9)
    root = separate_root(args.workspace)
    if args.action == "recover":
        return recover(root)
    if args.action in ("startup", "check-update"):
        return check_update(Workspace.open(root), requested=args.action == "check-update")

    if args.action == "update":
        repo = update_source(root)["repository"]
    elif args.action == "install":
        separate_root(root, CORE.parent)
        repo = repository(args.repo)
    else:
        if inside(root, SETTINGS).exists() and "release" in read_settings(root):
            raise ValueError("This workspace uses a stable release. Keep development work separate.")
        repo = None

    environment = doctor(args.arc9)
    if not environment["ready"]:
        return dict(environment, status="blocked")
    release = verify_candidate(repo) if repo is not None else None
    if args.action == "update":
        return activate(root, release)
    tag = core_tag()
    workspace = initialize(root, release=release)
    data = load_registry(workspace)
    if check_views(workspace, data):
        raise ValueError("Setup incomplete. Check the private lists before reviewing.")
    return {"status": "installed" if release else "development", "workspace": str(root),
            "core_path": str(CORE), "current": tag, "schema_version": data["schema_version"],
            "cases": len(data["cases"]), "ready": True}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name, help_text in (
        ("paths", "Show suggested paths without creating anything."),
        ("doctor", "Check local tools, account readiness and a synthetic case."),
        ("develop", "Use this development checkout with an explicit private workspace."),
        ("install", "Initialize a workspace for this stable release."),
        ("startup", "Check for updates only if due and idle. Never install."),
        ("check-update", "Check now without switching the installed version."),
        ("update", "Activate this newer stable release after the user requests it."),
        ("recover", "Restore the previous pair after an interrupted migration."),
    ):
        command = commands.add_parser(name, help=help_text)
        if name not in ("paths", "doctor"):
            command.add_argument("--workspace", required=True, type=Path)
        if name in ("doctor", "develop", "install", "update"):
            command.add_argument("--arc9", type=Path, help="Trusted installed arc9 skill directory.")
        if name == "install":
            command.add_argument("--repo", required=True, help="OWNER/quota-karma from the supplied GitHub URL.")

    args = parser.parse_args(argv)
    try:
        result = run(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        result = {"status": "blocked", "ready": False, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ready", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
