"""Render before approval. Validate, without repairing, at delivery."""

import re
from html.parser import HTMLParser


FOOTERS = {
    ("pr", True): "*AI-assisted review and testing.*",
    ("pr", False): "*AI-assisted review.*",
    ("issue", True): "*AI-assisted analysis and testing.*",
}

# Treat an existing attribution as input to review, never silently discard prose.
DISCLOSURE = re.compile(
    r"\bAI[- ]assist(?:ed|ance)\b|\bAI disclosure\b|\b(?:Codex|Claude|ChatGPT|Copilot) assisted\b"
    r"|\b(?:assisted|generated|written|drafted|reviewed) (?:by|with|using) (?:an? )?(?:AI|Codex|ChatGPT|Claude|Copilot)\b"
    r"|^\s*[*_]*(?:assisted|generated)-by:", re.I | re.M)


class _Containers(HTMLParser):
    """A blank line alone cannot escape collapsed or literal HTML blocks."""

    def __init__(self):
        super().__init__()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag in {"details", "summary", "pre", "code", "script", "style", "textarea", "template"}:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()


def footer(kind, tested, policy):
    if kind not in ("pr", "issue"):
        raise ValueError("Choose pr or issue.")
    if type(tested) is not bool or (kind, tested) not in FOOTERS:
        raise ValueError("A separate issue requires a verified reproduction.")
    if "disclosure" not in policy:
        return FOOTERS[kind, tested]
    rule = policy["disclosure"]
    if not isinstance(rule, dict) or set(rule) != {"source", "requirement", "tool"} or not all(
            isinstance(value, str) and value.strip() for value in rule.values()):
        raise ValueError("Document the project's disclosure requirement, source and tool.")
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .+/-]{0,62}[A-Za-z0-9+]", rule["tool"])
            or DISCLOSURE.search(rule["tool"])):
        raise ValueError("Expected a plain tool or model name.")
    return FOOTERS[kind, tested][:-2] + " with " + rule["tool"] + ".*"


def prose_lines(body):
    """Visit Markdown outside fenced examples. Reject ambiguous open fences."""
    fence = None
    for part in body.splitlines():
        if fence:
            if re.fullmatch(r" {0,3}" + re.escape(fence[0]) + "{%d,}" % len(fence) + r"[ \t]*", part):
                fence = None
            continue
        marker = re.match(r" {0,3}(\x60{3,}|~{3,})", part)
        if marker and (marker[1][0] != "\x60" or "\x60" not in part[marker.end():]):
            fence = marker[1]
        else:
            yield part
    if fence:
        raise ValueError("Close the Markdown fence, HTML block or comment before adding the disclosure.")


def render(body, kind, tested, policy):
    """Accept plain prose or the exact finished draft. Preserve code examples."""
    line = footer(kind, tested, policy)
    body = body.replace("\r\n", "\n").rstrip()
    suffix = "\n\n" + line
    if body.endswith(suffix):
        body = body[:-len(suffix)].rstrip()
    if not body.strip() or "\r" in body:
        raise ValueError("Provide a nonempty Markdown body.")
    html = _Containers()
    for part in prose_lines(body):
        if line in part or DISCLOSURE.search(part):
            raise ValueError("Remove the existing AI disclosure from the body before preparing it.")
        # An indented code example cannot close a surrounding HTML container.
        if not part.expandtabs(4).startswith("    "):
            html.feed(re.sub(r"(\x60+).*?\1", "", part) + "\n")
    if html.stack or html.rawdata.startswith("<!--"):
        raise ValueError("Close the Markdown fence, HTML block or comment before adding the disclosure.")
    return body + suffix


def check(draft, kind, tested, policy):
    if draft != render(draft, kind, tested, policy):
        raise ValueError("Missing or incorrect AI disclosure. Prepare and approve the complete draft again.")


def check_artifact(artifact):
    """Legacy approvals keep their original bytes. Never append during delivery."""
    policy = artifact["policy"] if "policy" in artifact else artifact["report"].get("policy", {})
    check(artifact["draft"], "pr", True, policy)
    return policy
