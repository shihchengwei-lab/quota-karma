"""Read a single GitHub PR with the installed gh CLI. All requests are GETs."""

import base64
import hashlib
import json
import re
from pathlib import PureWindowsPath
import subprocess

from review_identity import COMMIT, PR_URL, normalize_pr_url


# Full GitHub links as well as the shorthand used in PR and commit messages.
REFERENCE = re.compile(
    r"https://github\.com/(?P<linkrepo>[\w.-]+/[\w.-]+)/(?P<kind>pull|issues)/(?P<linknum>[1-9]\d*)"
    r"|(?<![\w/#])(?:(?P<repo>[\w.-]+/[\w.-]+))?#(?P<num>[1-9]\d*)\b", re.I
)
HUNK = re.compile(r"^@@ -(?P<old>\d+)(?:,(?P<old_count>\d+))? \+(?P<new>\d+)(?:,(?P<new_count>\d+))? @@")


def github_login():
    result = subprocess.run(["gh", "api", "--hostname", "github.com", "user", "--jq", ".login"], capture_output=True, timeout=30)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "Unable to verify the GitHub user")
    login = result.stdout.decode("utf-8").strip()
    if not login:
        raise ValueError("Missing GitHub login")
    return login


def api(endpoint, *, pages=False, allow_missing=False):
    command = ["gh", "api", "--hostname", "github.com", "--method", "GET"]
    if pages:
        command.extend(["--paginate", "--slurp"])
    result = subprocess.run([*command, endpoint], capture_output=True, timeout=120)
    if result.returncode:
        if allow_missing and b"(HTTP 404)" in result.stderr:
            return None
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "GitHub read failed")
    data = json.loads(result.stdout)
    if pages:
        if not isinstance(data, list) or not all(isinstance(page, list) for page in data):
            raise ValueError("Incomplete GitHub pages")
        return [item for page in data for item in page]
    return data


def independent_review(author, reviews, inline_comments):
    author = (author or "").casefold()
    empty_commented = {}
    for review in reviews:
        user = review.get("user") or {}
        login = user.get("login") or ""
        if (not login or login.casefold() == author or user.get("type") == "Bot"
                or login.casefold().endswith("[bot]")):
            continue
        state = review.get("state")
        body = re.sub(r"<!--.*?-->", "", review.get("body") or "", flags=re.S).strip()
        if state in ("APPROVED", "CHANGES_REQUESTED") or (state == "COMMENTED" and body):
            return {"kind": "review", "author": login, "state": state,
                    "url": review.get("html_url")}
        if state == "COMMENTED":
            empty_commented[review["id"]] = login

    if empty_commented:
        for comment in inline_comments():
            review_id = comment.get("pull_request_review_id")
            user = comment.get("user") or {}
            login = user.get("login") or ""
            body = re.sub(r"<!--.*?-->", "", comment.get("body") or "", flags=re.S).strip()
            if (review_id in empty_commented and login == empty_commented[review_id] and body
                    and user.get("type") != "Bot" and not login.casefold().endswith("[bot]")):
                return {"kind": "inline", "author": login, "state": "COMMENTED",
                        "url": comment.get("html_url")}
    return None

class PullRequest:
    def __init__(self, url):
        match = PR_URL.fullmatch(normalize_pr_url(url))
        if not match:
            raise ValueError("Expected a full GitHub PR URL")
        self.repo = f"{match['owner']}/{match['repo']}"
        number = match["number"]
        self.url = f"https://github.com/{self.repo}/pull/{number}"
        self.pull = f"repos/{self.repo}/pulls/{number}"
        self.issue = f"repos/{self.repo}/issues/{number}"

    def metadata(self):
        pr = api(self.pull)
        if pr["html_url"].lower() != self.url.lower() or not COMMIT.fullmatch(pr["head"]["sha"]):
            raise ValueError("GitHub returned a different PR or revision")
        return pr

    def repository(self):
        """Return current repository metadata used by candidate leverage ranking."""
        return api(f"repos/{self.repo}")

    def independent_review(self, author):
        """Return the first substantive review by another human, if any."""
        reviews = api(self.pull + "/reviews?per_page=100", pages=True)
        return independent_review(author, reviews, lambda: api(
            self.pull + "/comments?per_page=100", pages=True))

    def discussion(self):
        items = {}
        for category, endpoint in (
            ("comment", self.issue + "/comments"),
            ("inline", self.pull + "/comments"),
            ("review", self.pull + "/reviews"),
        ):
            for entry in api(endpoint + "?per_page=100", pages=True):
                if category == "review" and entry.get("state") == "PENDING":
                    continue
                key = f"{category}:{entry['id']}"
                items[key] = {
                    "url": entry["html_url"], "author": (entry.get("user") or {}).get("login"),
                    "body": entry["body"], "state": entry.get("state"), "path": entry.get("path"),
                    "updated": entry.get("updated_at") or entry.get("submitted_at"),
                }
        return items

    def _changed_file_entries(self, before=None):
        """Return complete /files entries while proving the PR did not change."""
        if before is None:
            before = self.metadata()
        files = api(self.pull + "/files?per_page=100", pages=True)
        after = self.metadata()
        if (before["head"]["sha"] != after["head"]["sha"]
                or before["base"]["sha"] != after["base"]["sha"]
                or before.get("changed_files") != after.get("changed_files")):
            raise ValueError("PR changed while reading files")
        expected = after.get("changed_files")
        if not isinstance(expected, int) or expected < 1 or len(files) != expected:
            raise ValueError("Incomplete changed file inventory")
        return files

    def changed_files(self, before=None):
        """Return the normalized PR inventory."""
        return self.changed_files_from_entries(self._changed_file_entries(before))

    def changed_file_evidence(self, before, expected):
        """Return complete unified patches for one pinned session inventory."""
        files = self._changed_file_entries(before)
        inventory = self.changed_files_from_entries(files)
        if sorted(inventory, key=lambda f: f["path"]) != expected:
            raise ValueError("Changed files differ from the pinned session")
        evidence = {}
        for item in files:
            patch = item.get("patch")
            if not isinstance(patch, str) or not patch.strip():
                raise ValueError(f"Missing text patch for {item['filename']}")
            additions = sum(line.startswith("+")
                            for line in patch.splitlines())
            deletions = sum(line.startswith("-")
                            for line in patch.splitlines())
            if additions != item.get("additions") or deletions != item.get("deletions"):
                raise ValueError(f"Incomplete patch for {item['filename']}")
            evidence[item["filename"]] = {
                "path": item["filename"], "status": item["status"],
                "previous_filename": item.get("previous_filename"),
                "additions": additions, "deletions": deletions, "patch": patch,
            }
        return evidence

    @staticmethod
    def changed_files_from_entries(files):
        result = []
        for index, item in enumerate(files):
            filename, status = item.get("filename"), item.get("status")
            if not isinstance(filename, str) or not filename or not isinstance(status, str) or not status:
                raise ValueError(f"Missing path or status on file {index}")
            entry = {"path": filename, "status": status}
            if item.get("previous_filename"):
                entry["previous_filename"] = item["previous_filename"]
            result.append(entry)
        return result

    def references(self, meta, discussion, tracked):
        timeline = api(self.issue + "/timeline?per_page=100", pages=True)
        sources = {PullRequest(url).url.casefold(): {"tracked"} for url in tracked}
        explicit = set(sources)
        for event in timeline:
            issue = (event.get("source") or {}).get("issue") or {}
            if event.get("event") == "cross-referenced" and issue.get("pull_request"):
                sources.setdefault(issue["html_url"].casefold(), set()).add("reverse")

        commits = api(self.pull + "/commits?per_page=100", pages=True)
        texts = [meta["title"], meta["body"], *(entry["body"] for entry in discussion.values()),
                 *(entry["commit"]["message"] for entry in commits)]
        for text in texts:
            for match in REFERENCE.finditer(text or ""):
                repo = match["linkrepo"] or match["repo"] or self.repo
                number = match["linknum"] or match["num"]
                url = f"https://github.com/{repo}/pull/{number}".casefold()
                sources.setdefault(url, set()).add("forward")
                if match["kind"] and match["kind"].lower() == "pull":
                    explicit.add(url)

        sources.pop(self.url.casefold(), None)
        related = {}
        for url, directions in sorted(sources.items()):
            other = PullRequest(url)
            # Shorthand can also identify an issue or a literal number in example text.
            if directions == {"forward"} and url not in explicit:
                issue = api(other.issue, allow_missing=True)
                if not issue or not issue.get("pull_request"):
                    continue
            pr = other.metadata()
            related[url] = {"head": pr["head"]["sha"], "state": pr["state"], "merged": pr["merged"],
                            "title": pr["title"], "description": pr["body"], "references": sorted(directions)}
        return related

    def snapshot(self, before=None, tracked=()):
        if before is None:
            before = self.metadata()
        discussion = self.discussion()
        related = self.references(before, discussion, tracked)
        after = self.metadata()
        if (any(before[k] != after[k] for k in ("updated_at", "state", "draft", "title", "body", "author_association"))
                or any(before[k]["sha"] != after[k]["sha"] for k in ("base", "head"))):
            raise ValueError("PR changed while reading discussion. Refresh and retry")
        return {"head": after["head"]["sha"], "base": after["base"]["sha"],
                "state": after["state"], "draft": after["draft"], "author_association": after["author_association"],
                "title": after["title"], "description": after["body"], "discussion": discussion, "related": related}


def material_bundle(pr, revision, paths, request, context=""):
    if not COMMIT.fullmatch(revision) or not request.strip() or not paths:
        raise ValueError("Supply the full revision, request and file list")
    paths = sorted(set(paths))
    for name in paths:
        for part in name.split("/"):
            if (not part or part in (".", "..") or part.casefold() == ".git" or part.endswith((" ", "."))
                    or PureWindowsPath(part).is_reserved() or any(c in '<>:"\\|?*' or ord(c) < 32 for c in part)):
                raise ValueError(f"Unsupported material path: {name}")
    meta = pr.metadata()
    revision = revision.lower()
    if revision not in (meta["head"]["sha"], meta["base"]["sha"]):
        commits = api(pr.pull + "/commits?per_page=100", pages=True)
        if not any(item["sha"] == revision for item in commits):
            raise ValueError("Cannot verify this revision against the PR")
    source = meta["head"].get("repo") if revision != meta["base"]["sha"] else meta["base"]["repo"]
    source_repo = (source or meta["base"]["repo"])["full_name"]
    git = f"repos/{source_repo}/git"
    commit = api(f"{git}/commits/{revision}")
    if commit["sha"] != revision:
        raise ValueError("Unexpected commit")
    trees = {}
    files = {}
    for name in paths:
        tree = commit["tree"]["sha"]
        parts = name.split("/")
        for i, part in enumerate(parts):
            if tree not in trees:
                listing = api(f"{git}/trees/{tree}")
                if listing["sha"] != tree or listing["truncated"]:
                    raise ValueError(f"Incomplete tree for {name}")
                trees[tree] = {item["path"]: item for item in listing["tree"]}
            entry = trees[tree].get(part)
            if not entry or (i < len(parts) - 1 and entry["type"] != "tree"):
                raise ValueError(f"Missing file at this revision: {name}")
            tree = entry["sha"]
        if entry["mode"] not in ("100644", "100755"):
            raise ValueError(f"Expected a regular file: {name}")
        blob = api(f"{git}/blobs/{tree}")
        if blob["encoding"] != "base64":
            raise ValueError(f"Unknown encoding: {name}")
        raw = base64.b64decode("".join(blob["content"].split()), validate=True)
        actual = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        if actual != tree or b"\0" in raw:
            raise ValueError(f"Binary or unverified file: {name}")
        try:
            files[name] = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Expected UTF-8 in {name}") from exc
    text = f"PR {pr.url}\nSource {source_repo}@{revision}\nPR head at collection {meta['head']['sha']}"
    if context:
        text += "\n\n" + context
    return {"request": request, "materials": {"text": text, "scope": paths, "files": files}}


def _context_ranges(patch, *, old_side=False, context_lines=80):
    ranges = []
    for line in patch.splitlines():
        match = HUNK.match(line)
        if not match:
            continue
        start = int(match["old" if old_side else "new"])
        count = int(match[("old_count" if old_side else "new_count")] or 1)
        ranges.append((max(1, start - context_lines), start + max(count, 1) + context_lines - 1))
    merged = []
    for start, end in ranges:
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def diff_material_bundle(pr, session, paths, evidence, request, context_lines=80):
    """Represent every changed hunk plus verified fixed-revision source context."""
    represented = {}
    for path in sorted(paths):
        item = evidence.get(path)
        if item is None:
            raise ValueError(f"Missing patch for {path}")
        removed = item["status"] == "removed"
        revision = session["base"] if removed else session["head"]
        source_path = item.get("previous_filename") if removed and item.get("previous_filename") else path
        full = material_bundle(pr, revision, [source_path], request)["materials"]["files"][source_path]
        lines = full.splitlines()
        ranges = _context_ranges(item["patch"], old_side=removed, context_lines=context_lines)
        if not ranges:
            raise ValueError(f"Missing patch hunk for {path}")
        excerpts = []
        covered = []
        for start, end in ranges:
            end = min(end, len(lines))
            covered.append(f"{start}-{end}")
            excerpts.append(f"@@ source lines {start}-{end} @@\n" + "\n".join(
                f"{number}: {lines[number - 1]}" for number in range(start, end + 1)
            ))
        omitted = len(lines) - sum(end - start + 1 for start, end in ranges)
        represented[path] = (
            f"### {path}\nStatus: {item['status']}; +{item['additions']}/-{item['deletions']}\n"
            f"Patch source: GitHub PR /files at pinned base/head\n"
            f"Verified {('base' if removed else 'head')} source: {revision}; context lines: {', '.join(covered)}; "
            f"omitted unchanged source lines: {max(0, omitted)}\n\n"
            f"```diff\n{item['patch']}\n```\n\n" + "\n\n".join(excerpts)
        )
    text = (
        f"PR {pr.url}\nBase {session['base']}\nHead {session['head']}\n"
        "Every changed hunk is included. Only unchanged source outside the declared context ranges is omitted.\n\n"
        + "Changed-path representations: " + ", ".join(sorted(represented))
    )
    return {"request": request, "materials": {
        "text": text, "scope": sorted(paths), "files": represented,
    }}
