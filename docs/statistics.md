# How the review figures are counted

[Product specification](../SPEC.md) · [Selected public reviews](https://shihchengwei-lab.github.io/portfolio/#cases)

## Historical snapshot · December 13, 2026

These are personal records from several versions of the workflow that preceded Quota Karma. They describe the reviewer's experience. The [five reviews of the new core](release.md) are excluded.

| Recorded measure | Count | Denominator | Share |
| --- | ---: | ---: | ---: |
| Distinct primary PRs included | 284 | 284 | 100% |
| No public comment by the reviewer | 199 | 284 | 70.1% |
| At least one public comment by the reviewer | 85 | 284 | 29.9% |
| Technical finding recorded as confirmed | 64 | 85 | 75.3% |
| Author reproduced the issue, acted on it or fixed it | 58 | 85 | 68.2% |

**Verification status.** Counts, arithmetic and the evidence behind all 64 technical confirmations were checked case by case on December 14, 2026. Each has a fixed-version reproduction, a maintainer response or a corresponding change that supports the reported behavior. Four rely on fixed-version local reproductions without maintainer confirmation. Only 12 records explicitly capture completion. The other 272 predate that field. Fix verification remains a separate measure and is incomplete.

## Counting rules

- Count a primary PR once. Repeated comments, follow-ups, comparisons and linked issues add no PRs. Exclude screening rejections and private security cases.
- `technical_findings` counts one problem per [explicit chain of evidence](../scripts/findings.md#finding-revisions) within each included PR. `confirmed_observations` counts problems whose current version has a confirmation basis. Private observations count. Several independent problems in one message still count separately. Old records stay separate until the reviewer explicitly links them.
- `reviews_with_recorded_findings` and `reviews_with_confirmed_observations` count PRs with at least one such problem or confirmation respectively. Neither changes the denominator for public feedback.
- Count a PR as commented only when there is a public review comment from the reviewer. Count verified manual and tool-posted comments together, once per PR. Do not count an internal draft, an approval or an unconfirmed delivery.
- Use **all commented PRs** as the denominator for technical confirmation and author action. Keep unanswered reports in that denominator. Silence alone establishes neither confirmation nor rejection.
- Technical confirmation means the reported behavior was established. It does not establish that the PR caused it, the author accepted the proposed remedy or a fix shipped.
- The historical rows can overlap. `author_acted` and `author_action_percent` keep their original definition, including reproduction. `author_reproduced_only` counts PRs whose recorded author action is still `reproduced`.
- `author_adopted` counts PRs where the author reported a fix (`fixed`) or acted (`acted`) with a corresponding change recorded as `committed`, `merged` or `verified`. Use `fix_status` for the specific repair. A general PR merge, an acknowledgement, a request, a proposed remedy or acceptance of PR responsibility alone supplies no adoption evidence. `author_adoption_percent` uses all commented PRs. Independent verification remains a separate measure.
- For [selection history](../scripts/ranking.md#compare-a-shortlist), group explicitly attributed responses by finding across evidence versions before counting PRs. A later fix supersedes reproduction alone for that finding. Another finding can still have only a reproduction. A PR with an adoption counts once toward cooperation, regardless of how many findings were adopted. An outcome recorded only for the PR gives no per-finding credit.
- A high no-comment share alone says nothing about accuracy. Do not set comment, confirmation or acceptance targets.

## Publishing a snapshot

Calculate the figures in the private workspace. Validate the underlying classifications, count distinct PRs and export only aggregate fields and the date for human review. Round percentages to one decimal place. If a denominator is zero, show the count and omit the rate.

Refresh the README and this page together at deliberate milestones. Lead with PR count, no-comment share and technical confirmation among commented PRs. Keep the author-action breakdown here. Label the cohort and retain the date. Never silently combine results from different definitions or imply historical figures predict release performance.

The public project must work without access to the private ledger. Use the existing portfolio for real examples. Do not publish raw cases, reviewer notes, evidence files or an invented showcase.
