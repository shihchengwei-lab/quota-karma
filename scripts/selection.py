"""Fixed participation rules and overridable discovery preferences."""

from dataclasses import dataclass
from datetime import datetime, timezone
import math

import contact_limits
from review_policy import require_policy as require_policy
from review_identity import normalize_pr_url
from workload import check_waiting, commitments, project_load, target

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


def within_age(created_at, now, preferences):
    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    age = (now - created).total_seconds() / 3600
    return preferences.min_age_hours <= age <= preferences.max_age_hours


def require_eligible(meta: dict) -> None:
    if meta.get("state") != "open" or meta.get("merged") or meta.get("draft") is not False:
        raise ValueError("Only open, unmerged, non-draft PRs are eligible.")
    if meta.get("author_association") not in ASSOCIATIONS:
        raise ValueError("The author's repository association is not eligible.")


def check_workflow(url, assessment, direct, reasons, warnings):
    """Require evidence about the contributor's whole workflow for this candidate."""
    if not isinstance(assessment, dict) or not isinstance(assessment.get("policy"), dict):
        reasons.append("Check AI workflow compatibility before selecting new work.")
        return
    candidate = target(url)
    field = "pr" if candidate[1] == "pull" else "issue"
    if not assessment.get(field) or target(assessment[field]) != candidate:
        reasons.append("The AI workflow assessment must match this candidate.")
        return
    policy = assessment["policy"]
    fit = policy.get("compatibility")
    if fit == "incompatible":
        reasons.append("Project AI rules prohibit part of this workflow. Skip this candidate.")
        return
    if field == "issue" and policy.get("submit") not in ("allowed", "silent"):
        reasons.append("Check AI permission for submitting code.")
        return
    private = direct and policy.get("comment") == "blocked"
    try:
        require_policy(policy, public=not private)
    except ValueError as exc:
        reasons.append(str(exc))
        return
    if private:
        warnings.append("Private review only. Public drafting is blocked.")
    if fit == "conditional":
        if direct:
            warnings.append("Confirm the extra personal duties before review: " + policy["basis"])
        else:
            reasons.append("Conditional AI workflow. Skip automatic selection: " + policy["basis"])
    elif fit != "compatible":
        reasons.append("Establish AI workflow compatibility from the project rules.")


def screen(pr, store, *, direct=False, preferences=Preferences(), now=None, meta=None,
           assessment=None):
    """A passed screen permits selection only. Review still needs policy and consent."""
    key = normalize_pr_url(pr.url)
    cases = store.data["cases"]
    candidate, _ = target(key)
    reasons, warnings = [], []
    try:
        entries = store.workspace.read_json("commitments.json")
    except FileNotFoundError:
        entries = []
        warnings.append("Registry only. Check external commitments before recommending new work.")
    load = project_load(cases, commitments(cases, entries), candidate)
    check_waiting(load["waiting_prs"], preferences, direct, reasons, warnings)
    if "prior_review" in load:
        reasons.append("Existing case. Resume or follow up instead.")
        return {**load, "valid": False, "pr": key, "reasons": reasons, "warnings": warnings}
    check_workflow(key, assessment, direct, reasons, warnings)
    meta = meta if meta is not None else pr.metadata()
    try:
        require_eligible(meta)
    except ValueError as exc:
        return {**load, "valid": False, "pr": key, "reasons": reasons + [str(exc)], "warnings": warnings}
    cooldown = contact_limits.reason(store.workspace, meta["user"]["login"], key, now)
    if cooldown:
        reasons.append(cooldown)
    if load["candidate_contact"]:
        reasons.append("Reconcile this PR's external entry before starting a review. Check the recorded scope.")
    if not direct:
        if not within_age(meta["created_at"], now or datetime.now(timezone.utc), preferences):
            reasons.append("Outside the selected PR age range.")
        if not reasons and not preferences.allow_reviewed and pr.independent_review(meta["user"]["login"]):
            reasons.append("Already reviewed by another person.")
    return {**load, "valid": not reasons, "pr": key, "reasons": reasons, "warnings": warnings,
            "author": meta["user"]["login"], "title": meta["title"], "description": meta["body"],
            "head": meta["head"]["sha"], "base": meta["base"]["sha"]}
