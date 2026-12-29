"""Read an ordered discovery result without filtering, reranking or screening it."""

from itertools import islice
import json
from pathlib import Path

from compact_output import result_path, saved_result
from review_identity import digest, normalize_pr_url
from review_registry import load_registry
from workload import reviewed


def prior_reviews(ws, rows):
    """Annotate positions without modifying cached search records or their order."""
    known = {normalize_pr_url(c["pr_url"]): c for c in load_registry(ws)["cases"] if reviewed(c)}
    matches = {}
    for position, row in rows:
        details = summary(position, row)
        url = details.get("url")
        if not url and details.get("repo") and details.get("number") and row.get("type") != "issue":
            url = f"https://github.com/{details['repo']}/pull/{details['number']}"
        if not isinstance(url, str):
            continue
        try:
            key = normalize_pr_url(url)
        except ValueError:
            continue
        if key in known:
            matches[str(position)] = key
    return matches

# Storage granularity is independent of how many candidates the agent requests.
BLOCK_SIZE = 64
BLOCKS = "candidates/blocks"


def configure(command):
    source = command.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="Complete ordered JSON list in the private workspace.")
    source.add_argument("--read", metavar="ID", help="Continue from a saved list, independent of the input file.")
    command.add_argument("--start", type=int, help="First position, counting from 1.")
    command.add_argument("--size", type=int, help="Rows to display this time (default 20).")
    command.add_argument("--full", action="store_true", help="Read every field in this batch.")
    command.add_argument("--item", action="append", type=int, metavar="N",
                         help="Read one full record by position instead of a batch. Repeatable.")
    command.set_defaults(compact=True)


def summary(position, row):
    """Show identity and comparison cues from GitHub or a private discovery script."""
    author = row.get("author") or row.get("user")
    if isinstance(author, dict):
        author = author.get("login")
    repo = row.get("repo") or row.get("repository")
    if isinstance(repo, dict):
        repo = repo.get("nameWithOwner") or repo.get("full_name")
    fields = {
        "position": position,
        "url": row.get("html_url") or row.get("pr_url") or row.get("url") or row.get("pr"),
        "repo": repo, "number": row.get("number"), "title": row.get("title"), "author": author,
    }
    return {key: value for key, value in fields.items() if isinstance(value, (str, int))}


def objects(stream):
    """Stream a JSON array. Let the standard decoder handle each complete object."""
    decoder = json.JSONDecoder()
    data, pos = "", 0

    def peek():
        nonlocal data, pos
        while True:
            while pos < len(data) and data[pos] in " \t\r\n":
                pos += 1
            if pos < len(data):
                return data[pos]
            data, pos = stream.read(65536), 0
            if not data:
                return ""

    if peek() != "[":
        raise ValueError("Expected a JSON array of candidate objects.")
    pos += 1
    if peek() != "]":
        while True:
            if peek() != "{":
                raise ValueError("Expected a candidate object.")
            while True:
                try:
                    row, pos = decoder.raw_decode(data, pos)
                    break
                except json.JSONDecodeError:
                    # A record may straddle reads or exceed the initial buffer.
                    more = stream.read(max(65536, len(data) - pos))
                    if not more:
                        raise
                    data, pos = data[pos:] + more, 0
            yield row
            separator = peek()
            if separator == "]":
                break
            if separator != ",":
                raise ValueError("Incomplete or invalid candidate list.")
            pos += 1
    pos += 1
    if peek():
        raise ValueError("Unexpected data after the candidate list.")


def save(ws, path):
    total = 0
    blocks = []
    with ws.path(path).open(encoding="utf-8-sig") as stream:
        rows = objects(stream)
        while block := list(islice(rows, BLOCK_SIZE)):
            key = digest(block)
            ws.create_json(result_path(BLOCKS, key), block)
            blocks.append(key)
            total += len(block)
    manifest = {"total": total, "block_size": BLOCK_SIZE, "blocks": blocks}
    identity = digest(manifest)
    ws.create_json(result_path("candidates", identity), manifest)
    return identity, manifest


def read_positions(ws, manifest, positions):
    loaded = {}
    for position in positions:
        block, offset = divmod(position - 1, manifest["block_size"])
        key = manifest["blocks"][block]
        if key not in loaded:
            loaded[key] = saved_result(ws, BLOCKS, key, None)
        yield loaded[key][offset]


def view(ws, args):
    if args.item and (args.start is not None or args.size is not None or args.full):
        raise ValueError("Use --item separately from batch options.")
    start = 1 if args.start is None else args.start
    size = 20 if args.size is None else args.size
    if start < 1 or size < 1:
        raise ValueError("Batch start and size must be positive.")

    if args.input is not None:
        identity, manifest = save(ws, args.input)
    else:
        identity = args.read
        manifest = saved_result(ws, "candidates", identity, None)

    total = manifest["total"]
    if start > max(1, total) or any(n < 1 or n > total for n in args.item or []):
        raise ValueError(f"Position outside the saved list of {total} candidates.")
    end = min(total, start - 1 + size)
    positions = args.item or range(start, end + 1)
    selected = list(read_positions(ws, manifest, positions))

    result = {"result_id": identity, "total": total}
    matches = prior_reviews(ws, zip(positions, selected))
    if matches:
        result["prior_reviews"] = matches
    if args.item:
        return {**result, "positions": args.item, "candidates": list(selected)}

    batch = list(selected) if args.full else [summary(n, row) for n, row in enumerate(selected, start)]
    return {**result, "start": start if total else 0, "end": end,
            "next_start": end + 1 if end < total else None, "candidates": batch}
