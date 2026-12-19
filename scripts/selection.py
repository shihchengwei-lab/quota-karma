"""Fixed participation rules and overridable discovery preferences."""

from dataclasses import dataclass
from datetime import datetime, timezone
import math

from review_policy import require_policy as require_policy
from review_session import ReviewStore, normalize_pr_url

ASSOCIATIONS = frozenset({"CONTRIBUTOR", "COLLABORATOR", "MEMBER", "OWNER"})


@dataclass(frozen=True)
class Preferences:
    min_age_hours: float = 8
    max_age_hours: float = 168
    allow_reviewed: bool = False
    waiting_limit: int = 3

    def __post_init__(self):
        for n in (self.min_age_hours, self.max_age_hours):
            if type(n) not in (float, int) or not math.isfinite(n) or n < 0:
                raise ValueError("A PR age must be a nonnegative number of hours.")
        if self.min_age_hours > self.max_age_hours:
            raise ValueError("The PR age range is reversed.")
        if type(self.waiting_limit) is not int or self.waiting_limit < 1:
            raise ValueError("The waiting limit must be a positive integer.")
        if type(self.allow_reviewed) is not bool:
            raise ValueError("allow_reviewed must be a boolean.")


def check_waiting(waiting, preferences, direct, reasons, warnings):
    if waiting >= preferences.waiting_limit:
        (warnings if direct else reasons).append(f"Awaiting replies on {waiting} PRs in this repository.")


def require_eligible(meta: dict) -> None:
    if meta.get("state") != "open" or meta.get("merged") or meta.get("draft") is not False:
        raise ValueError("Only open, unmerged, non-draft PRs are eligible.")
    if meta.get("author_association") not in ASSOCIATIONS:
        raise ValueError("The author's repository association is not eligible.")


def screen(pr, store: ReviewStore, *, direct=False, preferences=Preferences(), now=None, meta=None):
    """A passed screen permits selection only. Review still needs policy and consent."""
    key = normalize_pr_url(pr.url)
    existing = store.case(key)
    if existing and existing["review"]["kind"] != "screened_out":
        return {"valid": False, "pr": key, "reasons": ["Existing case. Resume or follow up instead."]}
    meta = meta if meta is not None else pr.metadata()
    reasons, warnings = [], []
    try:
        require_eligible(meta)
    except ValueError as exc:
        return {"valid": False, "pr": key, "reasons": [str(exc)]}
    repo = key.rsplit("/pull/", 1)[0]
    waiting = sum(
        normalize_pr_url(case["pr_url"]).rsplit("/pull/", 1)[0] == repo
        and (case.get("lifecycle") or {}).get("next_action") == "author_or_maintainer"
        for case in store.data["cases"]
    )
    check_waiting(waiting, preferences, direct, reasons, warnings)
    if not direct:
        created = datetime.fromisoformat(meta["created_at"].replace("Z", "+00:00"))
        age = ((now or datetime.now(timezone.utc)) - created).total_seconds() / 3600
        if not preferences.min_age_hours <= age <= preferences.max_age_hours:
            reasons.append("Outside the selected PR age range.")
        if not reasons and not preferences.allow_reviewed and pr.independent_review(meta["user"]["login"]):
            reasons.append("Already reviewed by another person.")
    return {"valid": not reasons, "pr": key, "reasons": reasons, "warnings": warnings,
            "author": meta["user"]["login"], "title": meta["title"], "description": meta["body"],
            "head": meta["head"]["sha"], "base": meta["base"]["sha"]}
