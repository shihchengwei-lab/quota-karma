# Compare candidates

## Compare a shortlist

Use the [activity selection rule](../SPEC.md#defaults-and-overrides). Omit `mode` or use `both` for a combined search. The agent supplies the candidates. Resolve missing searches or unavailable samples first. An empty pool needs an `empty_reason`.

In each discovery pool, set `exploration` to the workspace-relative [snapshot](discovery.md#explore-before-ranking). Put candidates for comparison in `items`. Record other inspected candidates in `checks` with `url`, `stage`, `reason` and `source` (a checked file or URL). Use the decisive stage once per candidate. Choose `demand`, `prior`, `eligibility`, `policy`, `capacity`, `contact`, `discussion` or `value`. Use `deferred` for missing evidence. Save the result privately with the input and snapshot. Ranking retains the reasons for its own skips.

Read each pool's `coverage`. A legacy input without a snapshot reports `coverage_unknown`. Fix `incomplete_search`, resolve `missing_evidence` or process the next pending rows for `continue`. Report the remaining counts for `budget_reached`. Only a fully accounted scope can report `scope_exhausted` or `no_added_value`. A ranked pool can still have pending rows. An empty list alone never establishes that a search was exhausted.

Each pool takes a `search` description with scope and evidence and an `items` array using the fields below. Add these fields to each item for the final comparison.

For the candidate file, use [Candidate policy](planning.md#candidate-policy) and [current issue demand](planning.md#current-issue-demand). For reviews include the [review value fields](session.md#review-value-fields).

| Field | Strongest first |
| --- | --- |
| `value` | `high` for a consequential, evidenced improvement, otherwise `material` |
| `uptake` | `supported` by a concrete demand or cooperation signal, `uncertain` when unclear, `weak` with contrary evidence |
| `cost` | Existing smallest useful verification effort, `check`, `change`, `ongoing` |
| `follow_up` | `light` for clarification, `bounded` for revisions and retesting, `ongoing` for continuing support |
| `basis` | Cite the evidence for the assessments and remaining uncertainty |

Only the winners of the independent rankings advance. The first different field above decides. Override the order with `priority` in the private adoption block, listing all four scales once. Neither contribution types nor raw reply rates transfer across activities. Verify the assessments against the returned evidence and rerun with corrections. For an exact tie, supply a top-level `tie` with a finalist's `candidate` and a specific `basis` after checking the distinguishing facts. With one eligible pool explain the other's absence. With neither, stop.

For example, combine two existing input files by putting their item arrays in `pools.submit.items` and `pools.review.items` with one top-level `viewer`. Record `pools.submit.search` and `pools.review.search` separately. Run the same command below. Read `finalists`, `recommendation`, `reason` and each pool's skips before final screening.

For an explicit activity, supply a single `mode` and `items` as below. Preserve the original order. Use a small shortlist for extra GitHub queries.

```powershell
python -X utf8 -B scripts/shortlist.py --workspace $workspace --input review-materials/shortlist.json --fetch
```

Example private input for an issue-backed proposal. Supply the same candidate-bound policy file as for `plan`. Set `excluded` to false only after checking all exclusions. Use `mode: review` for reviewing someone else's PR, with its PR URL, verified `author` login and a review kind. Use the contributor's actual login for `viewer`. For a proposal without an issue, establish demand separately. Never invent a target.

```json
{"mode":"submit","viewer":"contributor","items":[
  {"candidate":"https://github.com/example/lib/issues/10","policy":"review-materials/10.json",
   "excluded":false,"kind":"tests","capacity":"available","project":"clear",
   "impact":"material","benefit":"Cover the missing retry path","cost":"change",
   "simplest":"Replay one failed request","extra":"Maintainer requested durable coverage"}
]}
```

The normal planning checks run before sampling. Only material proposals marked `consider` advance. Stop for misclassified activities, missing evidence or unresolved obligations. An order is advice only. Apply normal screening, age, permission and workload checks before recommending one candidate. Never spend quota or post from this step.

A new workspace can compare candidates without contribution history or a custom strategy. With no cases and no external ledger the tool warns to confirm outside commitments. Existing cases still require the ledger. An unreadable or invalid ledger must be repaired.

By default all kinds share one tier, including new or omitted kinds. Cooperation is evidence only. Use the observed 14-day response rate to break ties when every candidate in the tier has enough data. Otherwise retain input order. The tool reports raw statistics without assigning response bands.

An optional `adoption` JSON fence in the private strategy overrides [defaults](adoption.py). Set `submit` and `review` independently to ordered arrays of kind groups, for example `"submit": [["guide", "example"], ["tests"]]`. Supply both `normal` and `active` percentage cutoffs to enable bands. Unknown samples share the middle band for ordering. Set `prefer_partnership` to true to place repeated silence last within a tier and prefer proven cooperation on response ties. Check decisive examples with `--evidence`.

`history` points to a private JSON array of `{mode, url, at, result}`. Record a dated GitHub PR link for each verified outcome. Use `accepted` for an approved or merged submission or for explicit adoption of review feedback. Use `requested` for an invitation and `silent` for a confirmed unanswered item dated at submission. Refresh stale entries before reuse. Keep withdrawals and superseded work separate.

For reviews, the registry supplies the original author action and fix status at comparison time. Do not backdate current outcomes. If the evidence identifies a specific finding, a history entry can include its `session_id` and `finding_id` together. Use `acknowledged`, `reproduced`, `acted` or `fixed` and the corresponding `fix_status` where known. The tool resolves these references to the first observation on this PR. See [counting rules](../docs/statistics.md#counting-rules).

Read `cooperation` for PR counts and `finding_outcomes` for explicitly identified findings. Use `--evidence` for the underlying outcomes. With `prefer_partnership` enabled, one adopted PR earns `positive`, two distinct PRs earn `established`. A response without adoption (`responded`) ties with no history (`new`). Two outstanding silent PRs aged at least 30 days and no adoption give `low`. A request applies only to the task in the [commitments list](planning.md#plan-the-next-step-offline).

Only `--fetch` allows missing public samples to be read via GitHub CLI. Reuse private snapshots for the same UTC day and scope. A query considers up to 40 PRs across all states created during the previous 90 days excluding the last 14 full days and today. Take up to 20 eligible, deduplicated cases. For submissions exclude staff, bots and self, then measure from creation to the first other human response. For reviews use the same author's earlier PRs here and measure from first outside feedback to an author response. Require a full 14 days of observation. Omit truncated discussions. Report the median among responders, unanswered count and 14-day rate over all eligible cases. Fewer than five is unknown by default.

This is a proxy. Role labels can change and comments, approvals and review summaries may miss inline-only replies, edits and off-platform context. Automation and administrative filtering are heuristic. Inspect ambiguous cases and mark unreliable comparisons unknown. Do not infer acceptance from a response.
