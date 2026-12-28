"""Bounded, read-only GitHub evidence for a shortlist. Never run on direct selection."""
import hashlib
import json
import re
import subprocess
from datetime import timedelta
from workspace import write_file

QUERY = """query($q:String!){
 search(query:$q,type:ISSUE,first:40){
  issueCount nodes{...on PullRequest{
   url createdAt author{login __typename} authorAssociation
   comments(first:15){totalCount nodes{url author{login __typename} createdAt lastEditedAt bodyText}}
   reviews(first:15){totalCount nodes{url author{login __typename} submittedAt lastEditedAt state bodyText comments{totalCount}}}
  }}
 }
}"""


def sample(ws, repo, author, cutoff, viewer, fetch=False):
    # One immutable snapshot per UTC day. Never turn a cache miss into zero responses.
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not all(
            re.fullmatch(r"[A-Za-z0-9-]+", user) for user in (viewer, author or viewer)):
        raise ValueError("Invalid GitHub repository or user")
    start = (cutoff - timedelta(days=90)).date()
    end = (cutoff - timedelta(days=15)).date()
    scope = f"author:{author}" if author else f"-author:{viewer}"
    query = f"repo:{repo} is:pr is:public created:{start}..{end} {scope} sort:created-desc"
    key = hashlib.sha256((QUERY + query).encode()).hexdigest()
    path = ws.material(f"review-materials/response-cache/{key}.json")
    calls = 0
    if not path.exists():
        if not fetch:
            raise FileNotFoundError(f"No snapshot for {repo}. Use --fetch once.")
        raw = subprocess.check_output(["gh", "api", "graphql", "-f", "query=" + QUERY,
                                       "-f", "q=" + query], timeout=60)
        result = json.loads(raw)
        if result.get("errors"):
            raise ValueError("Incomplete GitHub response")
        data = result["data"]["search"]
        data["query"] = query
        path.parent.mkdir(parents=True, exist_ok=True)
        write_file(path, json.dumps(data, ensure_ascii=False))
        calls = 1
    data = json.loads(path.read_bytes())
    if data["query"] != query:
        raise ValueError("Unexpected cached scope")
    return data, calls
