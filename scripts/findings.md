# Record and report findings

## First report

Use the [usefulness criteria](../SPEC.md#filtering-for-usefulness) for the first substantive report. This decision is independent of spending a review attempt or running an experiment.

For a verified observation, `finding` saves the technical evidence and returns `first_report`. For a static concern, or to reassess with changed evidence, use `assess-comment --report FILE` without a positional PR argument. It returns the assessment directly without registering a finding. `no-finding` returns a private recommendation with your basis. Keep the normal rules for unresolved questions and private referrals.

Start with the [finding fields](#findings-and-comments), omitting any prose draft. For static analysis omit `verification` if no results exist. Include the checked `policy`, `discussion_check` and `why_comment`. Explain what the reader could decide or verify more easily, or why speaking would add too little. A PR recommendation also requires the current `discussion_digest`. Add this object to the same report.

```json
{
  "comment_value": {
    "use": "supported",
    "contract": "violated",
    "benefit": "saved_work",
    "countercheck": "An unfiltered read returns both rows. The failing filter uses a path produced by the default writer."
  }
}
```

- `use` is `supported`, `artificial` or `unknown`. Describe the actual path in `usage_evidence`. Unknown frequency alone does not make a path artificial.
- `contract` is `violated`, `as_designed` or `unknown`. Use the independent `expectation_basis`. Record the strongest control or contrary evidence in `countercheck`.
- `benefit` is `decision`, `saved_work`, `covered`, `low` or `unknown`. For `attribution`, distinguish `introduced`, `promised_fix`, `pre_existing` outside scope, and `unknown`.

Only `pr_comment` supports drafting for this PR. `assess_issue` points to [separate investigation](../WORKFLOW-issue.md). `keep_private` stops the suggestion. `clarify` names missing evidence. None of these decisions spends quota, posts, closes the review or creates an obligation.

An incomplete assessment still allows a private observation. When policy prevents public drafting, `decision` stays `keep_private`. For ordinary findings, `value_decision` and `value_reason` preserve the independent judgment of usefulness. A more permissive report cannot override the original review authorization.

## Findings and comments

Use the [evidence criteria](../SPEC.md#independent-review-and-verification).

Record each observation with `finding PR --slice SLICE --result RESULT --obligation ID --report FILE`. The report identifies `pr_url`, `base_commit`, `head_commit`, `security` (`non_security`) and `security_basis`. Describe the `trigger`, `usage_evidence`, `expectation_basis`, `impact`, `attribution` and `attribution_basis`. Keep distinct `verification.expected` and `verification.result` values in the JSON types returned by the replay. A count of `0` is valid. Set `verification.confirmation_basis` only when independent evidence establishes the discrepancy. Keep that evidence in the private workspace.

Repeat `--obligation` for each supported obligation. Record a technical observation even when public drafting is blocked. Use `no-finding` only when no technical finding or unresolved question remains. Use `refer` for a security-only referral. For disposition and completion, see [follow-up](follow-up.md#follow-up-responsibility).

### Finding revisions

Use `status PR` to inspect `current_findings` across sessions. Each group gives the original and current IDs, session, source and version count. The underlying `findings` list preserves all observations. The first observation needs no extra flag. For another observation on this PR, add one of these options to [`finding`](#findings-and-comments).

| Situation | Additional arguments |
| --- | --- |
| Same failure with a clearer comparison or corrected attribution | `--revises CURRENT_ID --basis "The last row isolates the same failure"` |
| Same failure on another PR revision | Also supply `--previous-session SESSION_ID` for the earlier version |
| Independent problem | `--distinct --basis "The order still changes when the count is correct"` |

Apply [finding identity](../SPEC.md#when-evidence-changes). An exact retry of the current observation creates no version. Keep each result linked to the observations it produced. Use `current_findings` for counts, including when another result revises the same problem. Unknown recording dates stay empty.

The returned `id` identifies this observation for preparation, delivery and disposition. `lineage.root_id` stays with the problem. Revising any member of an unsent comment retires the entire draft and its approval. Prepare the new version and obtain fresh approval. Resolve uncertain delivery first.

For a completed review, check both records and use `review_cases.py --workspace WORKSPACE link-revision PR --session SESSION_ID --previous OLD_ID --current NEW_ID --basis REASON`. Use `--previous-session` if the older version belongs to another session of this PR. Within a session, the earlier observation must be private or withdrawn and unposted. This records the link without reopening work or changing an existing message. See [format compatibility](../docs/setup.md#user-requested-update) before the first link.
