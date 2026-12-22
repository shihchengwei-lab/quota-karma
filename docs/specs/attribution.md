# Review attribution

[Proposal status and release scope](../../SPEC.md#review-attribution-planned) · [Product principles](../../SPEC.md#product-principles)

Planned, outside v0.2.1. These rules cover public reviews of other people's PRs. Track [issue contributions](contribution.md#track-how-others-use-issue-evidence) separately.

## Decision rules

### Count the response to a review

Use all distinct primary PRs with verified public feedback as the denominator. Include unanswered comments. Count each PR once, even when it has several findings or linked fixes. Use follow-up issues and PRs as evidence only.

Report two figures side by side, each over that same denominator.

- **Direct confirmation or action** combines direct adoption (A) and direct confirmation (B). Show the breakdown.
- **Inferred adoption** covers matching changes without an explicit link to the review. Keep it separate even when a fix appears to match exactly.

Neither figure measures bugs fixed, merges, causation or review accuracy. Preserve [historical definitions](../statistics.md).

### Classify each PR once

Use the first supported row. Only A and B count toward the direct figure. Record the qualifying finding, what was adopted or confirmed and whether the underlying claim held up. A response to one finding does not validate the others.

| Classification | Evidence required |
| --- | --- |
| A · Direct adoption | An author or maintainer explicitly takes up the feedback in code, tests, documentation or a linked work item. A project member citing the review and carrying it into a fix also qualifies. |
| B · Direct confirmation | An author or maintainer explicitly confirms the reported behavior or limitation, even if it predates the PR, is intentional or falls outside the PR's scope. A promise to investigate, a thank-you or a scope objection alone is insufficient. |
| Inferred adoption | A later fix or test matches the specific case. Nobody explicitly ties it to the review, the prior-report check finds no earlier equivalent report or solution, and no evidence establishes that the change was made independently. |
| C · Independent evidence | Evidence establishes an independent reproduction or fix by another contributor, or an earlier report or fix already covers the case. A link to the original PR alone does not credit the review. |
| D · Reviewer verification only | The reviewer's own reproduction establishes the observation within the tested conditions. There is no qualifying external confirmation or adoption. |
| Unclassified | The evidence supports none of the above. Untested hypotheses, unanswered test suggestions and refuted premises do not count as reviewer verification. |

### Check attribution before publishing a count

- Start with the original comment and reviewed revision. Check replies, inline reviews, related issues and other PRs, including work that predates the comment or appeared after closure. Match the trigger, observed result and change. Editing the same file or removing a disputed path during a rewrite is insufficient.
- Before inferring adoption, compare the earliest available report and change against the comment. A later rebase can obscure an earlier fix. If the order or match is unclear, leave the inference uncounted. If another person or bot reports the same case after the reviewer but before the fix, disclose the competing report beside the inference.
- Keep the source links, dates, search scope, relevant revision and decision rationale in the private workspace. Reassess the affected PR when new evidence appears. Recalculate dated aggregates from those decisions without overwriting earlier snapshots or reopening resolved discussions merely to seek credit.

Separately sample reviews without comments. For each later report or fix, compare the original review decision with the scope, revision, evidence and [publication threshold](../../SPEC.md#filtering-for-usefulness) at the time. Count only qualifying findings overlooked or wrongly filtered. Record a human decision to decline a recommended comment separately. Mark insufficient records unknown. Report sampling limits and keep this audit outside both figures.

## Validation cases

Apply the first supported classification across the whole PR. Each row assumes no stronger evidence unless stated.

| Evidence | Expected decision |
| --- | --- |
| The author credits the review and adds a test that disproves the suspected bug. | A for the test. Record the bug as refuted. |
| The author confirms the limitation but declines a fix because it predates the PR. | B. The reply confirms behavior without assigning responsibility to the PR. |
| A later test matches the reported trigger and result. There is no earlier equivalent, explicit credit or evidence of independent development. | Inferred adoption. Disclose any intervening report, including a bot's. |
| A later fix matches the review, but its author documents an independent investigation and fix without using the review. | C. A missing credit alone would not establish independence. |
| The same change appears after the review in a rebase, but the original fix predates it. | C. If the author separately credits and adopts a new test from the review, A takes precedence. Count the PR once. |
| Only the reviewer reproduced the failure. The author responds with thanks. | D. Without a verified observation or other qualifying evidence, an unanswered suggestion stays unclassified. Both PRs remain in the denominator. |
| A later fix confirms a qualifying defect on a PR reviewed without comment. | Count a miss if the review wrongly dismissed it. If the reviewer declined a recommended comment, record that choice. Neither enters the public denominator. |
