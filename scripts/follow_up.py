"""Follow-up responsibility for a PR with public comments, separate from review progress."""

FIELDS = {
    "technical_result": frozenset({"confirmed", "refuted", "unknown"}),
    "pr_responsibility": frozenset({"accepted", "disputed", "unknown", "not_applicable"}),
    "author_action": frozenset({"none", "acknowledged", "reproduced", "acted", "fixed", "unknown"}),
    "fix_status": frozenset({"none", "proposed", "committed", "merged", "verified", "unknown", "not_applicable"}),
    "next_action": frozenset({"author_or_maintainer", "reviewer", "none"}),
}


def tracking(lifecycle):
    action = lifecycle["next_action"]
    if not isinstance(action, str) or action not in FIELDS["next_action"]:
        raise ValueError("Invalid lifecycle.next_action")
    return "archived" if action == "none" else "tracking"


def project(facts):
    """Older readers expect outcome on disk. It is never an independent decision."""
    return dict(facts, outcome="closed" if tracking(facts) == "archived" else "pending")


def validate(record, *, reading_history=False):
    if not isinstance(record, dict):
        raise ValueError("Expected a follow-up record")
    for field, allowed in FIELDS.items():
        if not isinstance(record.get(field), str) or record[field] not in allowed:
            raise ValueError(f"Invalid lifecycle.{field}")
    # Historical confirmation is already recorded as a technical fact.
    if reading_history and record.get("outcome") == "confirmed" and record["technical_result"] == "confirmed":
        return
    if record.get("outcome") != project(record)["outcome"]:
        raise ValueError("Conflicting lifecycle.outcome and next_action. Check the recorded responsibility.")


def change(facts, changes):
    fields = changes.keys() - {"outcome"}
    if not fields or not fields <= FIELDS.keys():
        raise ValueError("Supply only known follow-up facts or next_action")
    updated = {**facts, **changes}
    expected = project(updated)
    validate(expected)
    if "outcome" in changes and changes["outcome"] != expected["outcome"]:
        raise ValueError("Requested outcome conflicts with next_action")
    updated.pop("outcome", None)
    return updated


def after_comment(facts, *, close=False):
    """A new delivery opens follow-up unless explicitly closed. Keep reviewer obligations."""
    if facts is None:
        facts = dict(technical_result="unknown", pr_responsibility="unknown",
                     author_action="none", fix_status="none", next_action="author_or_maintainer")
    action = facts["next_action"]
    if close:
        action = "none"
    elif action == "none":
        action = "author_or_maintainer"
    return change(facts, {"next_action": action})
