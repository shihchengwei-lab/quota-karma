"""Read-only PR metadata in small GraphQL batches. No diffs or model calls."""
import json
import subprocess

from github_pr import PullRequest, independent_review
from selection import require_eligible

WIDTH = 15
FIELDS = """url state isDraft merged authorAssociation author{login}
reviews(first:20){pageInfo{hasNextPage} nodes{
  author{login __typename} state body url comments(first:3){
    pageInfo{hasNextPage} nodes{author{login __typename} body url}
  }
}}"""


def user(node):
    actor = node.get("author") or {}
    return dict(login=actor.get("login"), type=actor.get("__typename"))


def reviewed(pr):
    reviews, comments = [], []
    truncated = pr["reviews"]["pageInfo"]["hasNextPage"]
    for i, review in enumerate(pr["reviews"]["nodes"]):
        reviews.append(dict(review, id=i, user=user(review), html_url=review["url"]))
        truncated |= review["comments"]["pageInfo"]["hasNextPage"]
        for comment in review["comments"]["nodes"]:
            comments.append(dict(comment, pull_request_review_id=i, user=user(comment),
                                 html_url=comment["url"]))
    match = independent_review(pr["author"]["login"], reviews, lambda: comments)
    if match:
        return match["url"]
    return None if truncated else False


def classify(pr, url, login, preferences):
    if not pr or pr["url"].lower() != url.lower() or not pr.get("author"):
        return "unknown", "Missing PR identity"
    if not pr.get("authorAssociation"):
        return "unknown", "Missing author association"
    if pr["author"]["login"].lower() != login.lower():
        return "unknown", "Refresh author"
    try:
        require_eligible(dict(state=pr["state"].lower(), draft=pr["isDraft"],
                              merged=pr["merged"], author_association=pr["authorAssociation"]))
    except ValueError as exc:
        return "excluded", str(exc)
    if not preferences.allow_reviewed:
        review = reviewed(pr)
        if review is None:
            return "unknown", "Incomplete review pages. Use the full screen."
        if review:
            return "excluded", "Already reviewed: " + review
    return "pending", "Check policy, capacity, contacts and additional value"


def probe(rows, preferences):
    """Keep partial failures unresolved. Never infer eligibility from a missing response."""
    calls = 0
    for start in range(0, len(rows), WIDTH):
        chunk = rows[start:start + WIDTH]
        fields = []
        for i, row in enumerate(chunk):
            link = PullRequest(row["url"])
            owner, name = link.repo.split("/")
            number = link.url.rsplit("/", 1)[1]
            fields.append(f'x{i}:repository(owner:"{owner}",name:"{name}")'
                          f'{{pr:pullRequest(number:{number}){{{FIELDS}}}}}')
        calls += 1
        try:
            data = json.loads(subprocess.check_output(
                ["gh", "api", "graphql", "--hostname", "github.com", "-f",
                 "query=query {" + " ".join(fields) + "}"], timeout=90,
                stderr=subprocess.PIPE))["data"]
        except (OSError, subprocess.SubprocessError, ValueError, KeyError):
            data = {}
        for i, row in enumerate(chunk):
            pr = ((data or {}).get(f"x{i}") or {}).get("pr")
            try:
                state, reason = classify(pr, row["url"], row["author"], preferences)
            except (KeyError, TypeError, AttributeError):
                state, reason = "unknown", "Incomplete GitHub response"
            row.update(stage="metadata", status=state, reason=reason)
            if isinstance(pr, dict):
                row["association"] = pr.get("authorAssociation")
    return calls
