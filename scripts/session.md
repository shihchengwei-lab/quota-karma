# Review sessions

## One PR at a time

Use the [common command prefix](README.md#command-prefix). For screen and discussion evidence, see [compact results](discovery.md#compact-results).

| Action | What the agent supplies or receives |
| --- | --- |
| `screen` | The complete GitHub PR URL. Use [compact results](discovery.md#compact-results). Add `--direct` only for a user-selected PR. An optional `--preferences` JSON object can set `min_age_hours`, `max_age_hours`, `allow_reviewed` and `waiting_limit`. |
| `discussion` | Read current discussion and related PRs using the [index or changes](discovery.md#compact-results). The returned digest identifies the full snapshot in `.review-state/`. Check it for duplicates independently. |
| `session-start` | Repeat the screening options and supply the [plan and grant](#input-contracts) after explicit consent. Include [`--selection ID`](discovery.md#selection-evidence) when continuing from selection. Before spending, run the [pre-spend assessment](arc9.md#pre-spend-review-value). |
| `status`, `plan-revise` | Resume from recorded facts. See [plan fields](#input-contracts). |
| Review handoff | [Settings, reservation, execution and ingestion](arc9.md#arc9-handoff) |
| Findings | [First report](findings.md#first-report), [revisions](findings.md#finding-revisions) and [preparation](drafts.md#before-writing) |
| Public messages | [Delivery commands](drafts.md#ai-disclosure), [recovery](delivery.md#delivery-recovery) and [manual registration](delivery.md#manual-comments) |
| `renew` | Supply a new `--authorization` after a new user decision. Its cap is a total for this review. Past reservations still count. |
| `user-stop`, `screen-out` | Record a user stop or early rejection. A stopped review is not complete. |

## Resume a stopped review

When the user asks to resume, read `status PR` and copy `review.current_session_id`. Run `session-resume PR --session ID` only for a user-stopped review with unfinished work. Reconcile uncertain delivery first. The command checks eligibility, both revisions and the changed files. It preserves the stop decision in the session history, the evidence and the spent call budget. It neither calls arc9 nor posts a comment.

If the snapshot changed, reassess the new revision separately. Refresh the discussion and related changes before acting on saved findings. Resuming grants no additional calls or publication permission.

## Input contracts

- `--plan FILE` takes an object with `slices`. Each requires an `id`, changed `paths`, optional `dependencies` with a path and role, and a `boundaries` object. Address `success`, `error`, `stale_state`, `alternate_key_or_variant` and `ordering` with a `decision` of `required` or `not_applicable` and a concrete `basis`. A revision must keep the same slice IDs. A slice with live issued materials or results cannot be revised.
- For `--authorization FILE`, supply `pr`, `base`, `head`, `scope`, `user_event`, a positive integer `max_calls`, `arc9`, the checked [candidate policy](planning.md#candidate-policy) as `policy`, and [`review_value`](#review-value-fields). Pin both full revisions and use the exact `model`, `effort` and `tier` from `arc9-settings`.
- Use [the offline workflow fixture](../tests/test_workflow.py) for the plan, settlement and report shapes. Its evidence is synthetic and cannot be used to authorize a real review. See [finding fields](findings.md#findings-and-comments) for the technical report and [drafts](drafts.md#before-writing) for the message.

### Review value fields

Each review shortlist item and startup grant requires `review_value`. Include `pr`, full `base` and `head` revisions, nonempty `sources`, and the evidence fields `existing_evidence`, `gap`, `beneficiary`, `decision`, `check`, `cost` and `basis`. Set `unresolved` and `worth_cost` as booleans. Apply [marginal review value](../SPEC.md#marginal-review-value).
