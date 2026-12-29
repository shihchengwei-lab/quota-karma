"""Check current project facts without carrying a candidate decision forward."""

from datetime import datetime, timezone
from functools import cache
import re
import subprocess
from urllib.parse import quote

from finding_evidence import required_text
from github_pr import api
from review_identity import COMMIT, digest


def configure(cmd):
    cmd.add_argument("project", help="Target owner/repository.")
    cmd.add_argument("--list", action="store_true",
                     help="Show previous sources and scopes for comparison, without notes.")
    for kind in ("policy", "background"):
        cmd.add_argument("--" + kind, action="append", nargs=2, metavar=("SCOPE", "SOURCE"),
                         help="Current applicability and file path, optionally owner/repo:path.")
    cmd.add_argument("--record", action="append", nargs=2, metavar=("KEY", "NOTE"),
                     help="Record a checked fact against an exact source version and scope.")


def repository(name):
    if not re.fullmatch(r"[\w-]+/[\w.-]+", name, re.ASCII) or name.split("/")[1] in (".", ".."):
        raise ValueError("Expected owner/repository.")
    return name.lower()


def repository_info(read, repo):
    info = read(f"repos/{repo}")
    if (required_text(info, "full_name").lower() != repo
            or type(info["id"]) is not int or info["id"] <= 0):
        raise ValueError("Repository identity changed.")
    return info


def current_file(read, repo, path):
    """Resolve the official default branch once per run. Read tree metadata only."""
    root = f"repos/{repo}"
    info = repository_info(read, repo)
    branch = required_text(info, "default_branch")
    latest, = read(f"{root}/commits?sha={quote(branch, safe='')}&per_page=1")
    commit = latest["sha"]
    tree = latest["commit"]["tree"]["sha"]
    if not COMMIT.fullmatch(commit):
        raise ValueError("Unverified default branch.")
    parts = path.split("/")
    for index, part in enumerate(parts):
        if not COMMIT.fullmatch(tree):
            raise ValueError("Unverified source tree.")
        listing = read(f"{root}/git/trees/{tree}")
        if listing["sha"] != tree or listing["truncated"] is not False:
            raise ValueError("Incomplete source tree.")
        matches = [item for item in listing["tree"] if item["path"] == part]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous source.")
        entry = matches[0]
        tree = entry["sha"]
        if index < len(parts) - 1 and entry["type"] != "tree":
            raise ValueError("Expected a directory.")
    if (entry["type"] != "blob" or entry["mode"] not in ("100644", "100755")
            or not COMMIT.fullmatch(tree)):
        raise ValueError("Expected a regular file.")
    version = {"repository_id": info["id"], "branch": branch, "blob": tree, "mode": entry["mode"]}
    return version, f"https://github.com/{repo}/blob/{commit}/{quote(path)}"


def check(ws, args):
    project = repository(args.project)
    directory = ws.material(f"review-materials/project-evidence/{digest(project)}")
    if args.list:
        if args.record or args.policy or args.background:
            raise ValueError("List previous scopes separately from checking current ones.")
        previous = {}
        for path in sorted(directory.glob("*.json")):
            identity = ws.read_json(path)["identity"]
            if identity["project"] != project or path.stem != digest(identity):
                raise ValueError("Mismatched project evidence.")
            fact = {k: identity[k] for k in ("kind", "scope", "source")}
            previous[digest(fact)] = fact
        return {"project": project, "previous": list(previous.values())}

    records = dict(args.record or [])
    if len(records) != len(args.record or []) or any(not note.strip() for note in records.values()):
        raise ValueError("Supply one nonempty note per key.")

    @cache
    def read(endpoint):
        try:
            return api(endpoint)
        except (OSError, ValueError, subprocess.SubprocessError):
            return None

    result = {"project": project, "reused": [], "check": [], "unverified": []}
    current = {}
    for kind in ("policy", "background"):
        for scope, source in getattr(args, kind) or []:
            owner, _, path = source.rpartition(":")
            repo = repository(owner) if ":" in source else project
            if (not scope.strip() or "\\" in path
                    or any(part in ("", ".", "..") for part in path.split("/"))):
                raise ValueError("Supply a current scope and repository-relative path.")
            fact = {"kind": kind, "scope": scope, "source": f"{repo}:{path}"}
            try:
                project_id = repository_info(read, project)["id"]
                version, url = current_file(read, repo, path)
            except (KeyError, TypeError, ValueError):
                result["unverified"].append(fact)
                continue
            # Bind the reading to the file, not unrelated commits on the same branch.
            identity = {"project": project, "project_id": project_id, **fact, **version}
            current[digest(identity)] = (identity, fact, url)

    if not current and not result["unverified"]:
        raise ValueError("Supply current --policy or --background sources.")
    # One file can change during reading. Keep independently verified facts.
    rejected = sorted(records.keys() - current.keys())
    if rejected:
        result.update(valid=False, rejected=rejected)

    pending = []
    for key, (identity, fact, url) in current.items():
        path = ws.material(directory / f"{key}.json")
        if path.exists():
            saved = ws.read_json(path)
            if saved["identity"] != identity or (key in records and saved["note"] != records[key]):
                raise ValueError("Conflicting project evidence. Check the source and scope.")
        elif key in records:
            saved = {"identity": identity, "note": records[key], "url": url,
                     "checked_at": datetime.now(timezone.utc).isoformat()}
            pending.append((path, saved))
        else:
            result["check"].append({**fact, "url": url, "key": key})
            continue
        result["reused"].append({**fact, "url": url, "note": required_text(saved, "note"),
                                 "checked_at": required_text(saved, "checked_at")})
    if pending:
        with ws.locked():
            for path, saved in pending:
                ws.create_json(path, saved)
    return result
