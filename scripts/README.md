# Running the shared core locally

These commands are for development and for the Codex agent. Use Python 3.11 or newer. The core and its offline tests use the standard library.

For an installation, start with [the setup guide](../docs/setup.md). Run `python -X utf8 -B scripts/setup.py paths` to see suggested directories and `python -X utf8 -B scripts/setup.py doctor` to check the environment. Use `setup.py ACTION --workspace ABSOLUTE_PATH` for setup and update commands. Review commands take the workspace argument **before** the action.

## Verify without a live project

Run from the repository root on Windows. On Linux, use `python3` in place of `python`.

```powershell
python -X utf8 -B -m unittest discover -s tests
```

The suite creates temporary workspaces. It simulates GitHub, arc9 and Docker. It needs no account, model quota or public posts. Passing it does not count toward the [five real reviews](../docs/release.md).

## Initialize a new private workspace for offline development

Choose a new, empty directory outside this checkout. Do not point these commands at an existing review project. The example uses an ordinary user-owned directory.

```powershell
$workspace = Join-Path $HOME 'Documents\Quota Karma'
python -X utf8 -B scripts/review_cases.py --workspace $workspace init
python -X utf8 -B scripts/review_cases.py --workspace $workspace check
python -X utf8 -B scripts/review_cases.py --workspace $workspace stats
```

Open the resulting directory in Codex. It contains an instruction file pointing back to the shared core, local language and strategy settings, an empty case registry, generated lists and private working directories. Change selection preferences in the workspace's `strategy.md`. Repeating setup preserves local content. A missing registry in an established workspace requires recovery, never a silent reset.

Other file arguments resolve inside the named workspace regardless of the current directory. Run scripts using their absolute core paths when working elsewhere. The program writes no cases to the checkout. Keep shell transcripts and any redirected output private too.

`review_cases.py refresh` rebuilds lists from the registry after an interrupted update. Handwritten views are never replaced. The statistics command emits only counts, percentages and the snapshot time.

### Follow-up responsibility

For a PR with a verified public comment, use `review_cases.py --workspace WORKSPACE update-lifecycle PR --next-action none` when no work remains. Use `author_or_maintainer` to wait or `reviewer` when you owe a response. Update only the facts that changed. See `--help` for the other fields.

The next actor determines both the list and the compatibility field `outcome`. No actor means archived and `closed`. Either actor means tracked and `pending`. An older command may supply a matching outcome as a consistency check. Technical confirmation, author action, fix verification and review completion are separate. A new public comment reopens archived follow-up unless explicitly closed. Recording the same comment again leaves responsibility unchanged unless you explicitly close it.

## Before reading diffs

Check the private registry before fetching a patch, opening files or assessing review value. The [candidate index](#browse-candidates-in-batches) flags existing reviews in `prior_reviews` by position. It preserves the original order, duplicates and full records. For a direct link, an external search or a missing flag, run `discovery-check PR` with the [usual workspace prefix](#browse-candidates-in-batches). Use a canonical PR link when the search cannot identify the repository and number.

| Result | Next step |
| --- | --- |
| `screen` | Continue normal screening, including project policy. No prior review or checked selection was supplied. |
| `skip` | The reviewed revisions and discussion match. Skip the diff. |
| `check_context` | Verify missing history or discussion before drawing conclusions. Keep existing cases out of the new-work pool. |
| `reuse` | Carry forward the checked selection facts. |
| `inspect_changes` | Inspect only the indicated sources, their dependencies and any new contradictions. A changed revision calls for comparing paths before reading affected hunks. |

For existing cases the command reads current discussion and related PRs without requesting files. It can compare against a published snapshot. After checking the revisions and discussion, supply `--checked DIGEST` from that check for the next comparison. Never advance the baseline merely because a snapshot was fetched. With only a saved GitHub PR response, `--metadata PATH` compares both full revisions offline. Counts and timestamps cannot establish discussion equality.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace discovery-check $pr
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace discovery-check $pr --checked $checkedDigest
```

For a candidate with a [saved selection](#selection-evidence), pass `--selection ID`. On matching revisions and file count, the command reuses the file evidence and compares full discussion records. A revision or inventory change requires a fresh file inventory. Inspect the changed paths and facts in the result. Resolve changes using the existing selection commands. Final startup still validates the complete inventory. No discovery result grants approval, reopens a review or changes [follow-up obligations](../SPEC.md#close-the-review).

## Browse candidates in batches

For discovery, have the search process write all candidate objects as one JSON array in the private workspace. Collect all pages and sources in scope, preserving original fields, order and duplicates. Pass the file directly to `candidates`. Keep search and ranking decisions independent of batch size. Skip this step for a directly named PR.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace candidates --input review-materials/search.json --size 10
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace candidates --read $resultId --start 11 --size 10
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace candidates --read $resultId --item 14
```

The first command saves the entire list under `review-materials/candidates/` and returns a short index. Positions start at 1. Use its `result_id` and `next_start` to continue, even if the next batch size changes. The default size is 20. Use `--full` for an entire batch with all fields or repeat `--item N` to retrieve specific records across batches.

Keep the ID and next unread position in the private selection note when pausing. A null `next_start` means the saved list is exhausted. Verify upstream search coverage separately. If the search expands, save the combined results with `--input` and use the returned ID. Apply the usual live screening checks before recommending a PR.

## Compact results

For `plan`, `screen` and `discussion`, start with `--compact`. The same checks run against complete inputs. Without this flag, fresh commands keep their original full output.

| Command | What stays visible | What to read when needed |
| --- | --- | --- |
| `plan` | Queue counts, candidate decision, reasons, warnings, task and project workload | Check nonempty `owed`, `requested` and unresolved `recent` queues before discovery. Inspect `waiting`, `project_contacts` or `archived_contacts` to assess capacity or history. |
| `screen PR` | Eligibility, reasons, warnings, current contacts by state, prior review and available revision details | Read `description` in full for a qualifying candidate. Resolve relevant contacts before recommending. |
| `discussion PR` | Revisions, status, a comment index with short excerpts and a related PR index | Read `description`, individual IDs such as `inline:42`, or a related PR URL. Use `discussion` or `related` for a complete group. |

Repeat the command name and PR if applicable with `--read ID` alone for the exact saved result, or add `--item KEY` for each field or record. Use `result_id` for plans and screens and `discussion_digest` for discussions. Reads are offline. They cannot establish current status.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace plan --read $planId --item owed --item requested
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace screen $pr --read $screenId --item description
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace discussion $pr --compact --since $previousDigest
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace discussion $pr --read $newDigest --item comment:7
```

Use `--since` when the earlier discussion has already been checked. It fetches a fresh snapshot and reports changed PR fields, added or edited entries and removed IDs for both groups. Read removals from the old snapshot. Check the full text whenever an excerpt could hide a duplicate, resolution or change of meaning.

## Optional contact cooldown

Keep a single private contact ledger for the workspace. There is no default waiting period. Enable it with one JSON block in the selected strategy. This example uses illustrative values.

```cooldown
{"hours":48,"days":7,"limit":3,"ledger":"contacts.json"}
```

Create the ledger as a JSON array before enabling the rule. Seed it from verified interactions across repositories. A missing or invalid ledger stops selection and delivery. A record looks like this.

```json
{"login":"writer","target":"https://github.com/example/lib/pull/4","at":"2026-01-03T13:22:10Z","kind":"initial","source":"https://github.com/example/lib/pull/4#issuecomment-101"}
```

- Use GitHub login, original UTC time and a verified source. One initial approach per recipient and thread counts across repositories. Only the original contact starts a clock. Same-thread replies, verified invitations and private reviews add no count. For a reply or invitation outside the ledger, first record `reply` or `invited` with its exact thread, recipient and evidence. Never transfer an invitation to another PR. These exceptions confer no approval.
- Keep the ledger current for outside activity and renamed accounts. On manual comment registration the core records the PR author and explicit mentions. Check imported times against the original comment if it was edited. Do not treat a PR author's activity on someone else's submission as an approach by you.
- Use `plan --candidate URL --author LOGIN` and include `author` in shortlist items. Refresh from GitHub before screening. Screening and review startup check the PR author even for direct links. A fresh decision uses the later of the most recent contact plus the interval and the Nth most recent plus the rolling window. At the exact expiry time that contact no longer blocks a new approach.
- Preflight and publication recheck the recipient. The PR author and explicit @mentions count. For issues addressed to a specific person without a mention include `recipient` in the approved report. General issues without a recipient add no contact. The body scan skips fenced examples and matched single-line backtick spans. Check quoted prose, HTML and indented examples manually because they can still count.
- Immediately before sending, the core reserves new contacts under the workspace lock. A pending entry blocks further approaches until [delivery recovery](#delivery-recovery) confirms the contact or releases an unsent reservation.

## Compare a shortlist

For “what next?” without an activity, gather both unclaimed issues with verified demand and open PRs from other authors. Omit `mode` or use `both`. The agent gathers the candidates. The command checks the supplied pools and compares them. A missing search or unavailable sample must be resolved before recommending. A completed search with no candidates requires an `empty_reason`.

Each pool takes a `search` description with scope and evidence and an `items` array using the fields below. Add these fields to each item for the final comparison.

The same policy check applies to `plan --candidate`, single-activity searches and both pools. For a new issue-backed submission, include `policy.submit` in the issue assessment. Use `allowed` for explicit permission or `silent` after checking the rules and finding no applicable restriction. Missing, unknown or blocked permission defers the proposal before response sampling. Reviewing someone else's PR does not require submission permission. Check the entire workflow, including follow-up.

| Field | Strongest first |
| --- | --- |
| `value` | `high` for a consequential, evidenced improvement, otherwise `material` |
| `uptake` | `supported` by a concrete demand or cooperation signal, `uncertain` when unclear, `weak` with contrary evidence |
| `cost` | Existing smallest useful verification effort, `check`, `change`, `ongoing` |
| `follow_up` | `light` for clarification, `bounded` for revisions and retesting, `ongoing` for continuing support |
| `basis` | Cite the evidence for the assessments and remaining uncertainty |

Only the winners of the independent rankings advance. The first different field above decides. Override the order with `priority` in the private adoption block, listing all four scales once. Neither contribution types nor raw reply rates transfer across activities. Verify the assessments against the returned evidence and rerun with corrections. For an exact tie, supply a top-level `tie` with a finalist's `candidate` and a specific `basis` after checking the distinguishing facts. With one eligible pool explain the other's absence. With neither, stop.

For example, combine two existing input files by putting their item arrays in `pools.submit.items` and `pools.review.items` with one top-level `viewer`. Record `pools.submit.search` and `pools.review.search` separately. Run the same command below. Read `finalists`, `recommendation`, `reason` and each pool's skips before final screening.

For an explicit activity, use the single-mode input below. After addressing owed work, compare only feasible candidates of similar technical value and cost in the same activity. Skip direct requests. Keep the full search and its original order. Use a small shortlist for the extra GitHub queries. Check exclusions, current policy for the actual activity, project load, duplicates, feasibility and demand first. Never use a review-only permission as permission to submit code.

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

Compare only technically comparable candidates. By default all kinds share one tier, including new or omitted kinds. Cooperation is evidence only. Use the observed 14-day response rate to break ties when every candidate in the tier has enough data. Otherwise retain input order. The tool reports raw statistics without assigning response bands.

An optional `adoption` JSON fence in the private strategy overrides [defaults](adoption.py). Set `submit` and `review` independently to ordered arrays of kind groups, for example `"submit": [["guide", "example"], ["tests"]]`. Supply both `normal` and `active` percentage cutoffs to enable bands. Unknown samples share the middle band for ordering. Set `prefer_partnership` to true to place repeated silence last within a tier and prefer proven cooperation on response ties. Check decisive examples with `--evidence`.

`history` points to a private JSON array of `{mode, url, at, result}`. Record a dated GitHub PR link for each verified outcome. Use `accepted` for an approved or merged submission or for explicit adoption of review feedback. Use `requested` for an invitation and `silent` for a confirmed unanswered item dated at submission. Refresh stale entries before reuse. Keep withdrawals and superseded work separate.

For reviews, the registry supplies the original author action and fix status at comparison time. Do not backdate current outcomes. If the evidence identifies a specific finding, a history entry can include its `session_id` and `finding_id` together. Use `acknowledged`, `reproduced`, `acted` or `fixed` and the corresponding `fix_status` where known. The tool resolves these references to the first observation on this PR. See [counting rules](../docs/statistics.md#counting-rules).

Read `cooperation` for PR counts and `finding_outcomes` for explicitly identified findings. Use `--evidence` for the underlying outcomes. With `prefer_partnership` enabled, one adopted PR earns `positive`, two distinct PRs earn `established`. A response without adoption (`responded`) ties with no history (`new`). Two outstanding silent PRs aged at least 30 days and no adoption give `low`. A request applies only to the task in the [commitments list](#plan-the-next-step-offline).

Only `--fetch` allows missing public samples to be read via GitHub CLI. Reuse private snapshots for the same UTC day and scope. A query considers up to 40 PRs across all states created during the previous 90 days excluding the last 14 full days and today. Take up to 20 eligible, deduplicated cases. For submissions exclude staff, bots and self, then measure from creation to the first other human response. For reviews use the same author's earlier PRs here and measure from first outside feedback to an author response. Require a full 14 days of observation. Omit truncated discussions. Report the median among responders, unanswered count and 14-day rate over all eligible cases. Fewer than five is unknown by default.

This is a proxy. Role labels can change and comments, approvals and review summaries may miss inline-only replies, edits and off-platform context. Automation and administrative filtering are heuristic. Inspect ambiguous cases and mark unreliable comparisons unknown. Do not infer acceptance from a response.

## Plan the next step offline

Codex can prepare a private `commitments.json` at the workspace root from verified records. Refresh it before use. Use `[]` only after checking for outstanding work outside the review registry.

```json
[
  {"url":"https://github.com/example/lib/issues/7#issuecomment-12","state":"waiting","task":"Await a decision on partial writes"},
  {"url":"https://github.com/example/lib/pull/9#issuecomment-34","state":"requested","task":"Rerun the agreed benchmark"}
]
```

Keep one current entry per issue or PR. Use `owed` for commitments to act, `requested` for a specific invitation, `waiting` for a decision owed by others and `recent` for other recent contacts. Link the evidence and describe only the actual task. Remove obsolete entries. Active and pending reviews come from the registry automatically. Do not duplicate them. The command cannot verify freshness, invitations, impact or available time.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace plan --compact
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace plan --compact --candidate https://github.com/example/lib/issues/11 --policy review-materials/issue-11.json --capacity available --project clear --impact material --cost check --benefit "Help packagers verify Windows support" --simplest "Install one wheel"
```

Apply [planning requirements](../SPEC.md#contribution-planning) to the output. A matching `follow_up` identifies only the recorded task for discussion, even when time is tight. Confirm capacity before accepting it. Check `recent` for older tracked reviews with an unknown next actor. For new work, use `tight` if concurrent revisions and retests would strain capacity, or `crowded` if decisions are piling up at the project. Either condition or an unknown assessment means `defer`. See [selection limits](../SPEC.md#defaults-and-overrides) for which contacts count.

Supply the impact (`minor` or `material`), benefit, cheapest alternative and cost (`check`, bounded `change` or `ongoing` maintenance). Missing context yields `clarify`. Beyond a check, minor impact or missing `--extra` evidence for the added cost yields `narrow`. A `consider` result permits discussion only. This optional planning aid never screens, approves, posts or changes the registry.

Use the same `--preferences` for `plan --candidate`, `screen` and `session-start`. Each reads current commitments and counts distinct waiting PRs in that repository. Only planning requires the external list. If absent, screening and startup warn that only registry work is visible. Confirm external workload before recommending new work. Fix unreadable, malformed or conflicting lists first.

Use [compact results](#compact-results) to inspect current work and prior feedback. Comment registration times can be missing or later than posting. Check linked discussions before inferring recency or outstanding pressure. History alone adds no waiting PRs. If `candidate_contact` identifies an external entry for this PR, reconcile its scope and ownership before starting a new review. Never discard an outstanding obligation to pass screening.

Pass `--direct` for a [directly selected PR](../SPEC.md#defaults-and-overrides). Read the returned warnings before proceeding.

### Project evidence

Before using project facts, apply the [reuse rules](../SPEC.md#reusing-project-evidence). Run this check separately from the offline planner. Use `--list` to recover past source paths and scope labels without reading old notes. Compare them with the current project and candidate. Include newly applicable sources. Omit obsolete ones only after resolving their status.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace project-evidence example/lib --list
$sources = @('--policy', 'review:project', 'CONTRIBUTING.md', '--background', 'build:windows', 'docs/build.md')
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace project-evidence example/lib @sources
```

Repeat `--policy SCOPE SOURCE` or `--background SCOPE SOURCE` per fact. Use a stable scope for the actual activity, applicable paths and conditions. Keep project-wide rules separate from local overrides. A path refers to the project's current default branch. Use `owner/repo:path` for another official source, such as `example/.github:CONTRIBUTING.md`.

- Use `reused` notes with their original check dates and current source links.
- For each `check` item, read the relevant passage at the returned revision. Repeat the command with `--record KEY "short verified fact"` per new note. Copy the item's key. The command checks again before saving. If a key appears in `rejected`, resolve its current entry. Other matching entries can still be saved.
- Resolve each `unverified` item directly. For sources outside GitHub default branches, compare the official location, current immutable version or fresh content digest and scope with the private record. If any cannot be established, recheck that item.

The command checks the supplied files. The agent identifies applicable sources, checks for missing guidance and interprets the rules. Keep candidate decisions and live observations out of the notes.

### Candidate policy

For new work, use [current project evidence](#project-evidence) to [classify the fit](../SPEC.md#ai-workflow-compatibility) for this candidate. Pass the same workspace file to `plan --candidate URL --policy FILE` and `screen URL --policy FILE`. Use `issue` instead of `pr` for issue planning. Copy the checked `policy` into the matching `session-start` authorization. The commands enforce that decision and check the candidate, evidence and permissions. They do not infer project rules from prose.

```json
{
  "pr": "https://github.com/example/lib/pull/12",
  "policy": {
    "source": "https://github.com/example/lib/blob/main/CONTRIBUTING.md",
    "basis": "AI review is allowed. Authors must personally rewrite comments before posting, beyond the usual approval step.",
    "review": "allowed",
    "comment": "allowed",
    "compatibility": "conditional"
  }
}
```

This example yields `defer` and `valid: false` in automatic discovery. Only `compatible` passes by default. Use `silent` only for a checked absence of rules on that activity. A missing classification, source or basis cannot qualify. A policy check does not grant permission to send a message. Inventory and recorded follow-ups need no new candidate file.

### Selection evidence

For a passing candidate, use the `result_id` from `screen PR --compact` to capture the complete file list and discussion together. Use the returned `selection_id` as `$capture`. Record only facts checked against that snapshot.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace discussion $pr --compact --screen $screenId
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace selection-note $pr --selection $capture --fact goal "Count every row once." description --fact check "Compare empty row counts." file:count.py comment:7
```

Save the new `selection_id` as `$note` in the private selection record. Each `--fact NAME TEXT SOURCE [SOURCE ...]` names all sources needed for one fact.

- Use `base`, `head`, `title`, `description` or `author` for PR details. Use `scope` for paths and renames, `files` for the whole change or `file:PATH` for one file.
- Use a discussion ID or related PR URL for one record. Claims about absence or coverage need the whole `discussion` or `related` group. Check external issues and [project evidence](#project-evidence) separately.

Before planning from the note, run `selection-check`. At startup use the same note with the usual screening options, plan and authorization.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace selection-check $pr --selection $note
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace session-start $pr --selection $note --plan $plan --authorization $grant
```

Both commands compare fresh evidence. A mismatch stops startup before opening a session. Read the report under `selection` on startup or directly from `selection-check`.

1. Inspect `changes` and `recheck`. Use [the discussion index](#compact-results) to read full changes or removed entries. Check whether additions affect any `reused` facts whose original sources still match.
2. After checking the differences, run `selection-note PR --selection CURRENT_ID --reviewed` with the report's `current_id`. Repeat `--fact` only for affected facts, even when their conclusion holds. Use `--drop NAME` for obsolete facts. If only `recheck` remains, update those facts without `--reviewed`.
3. Save the returned `selection_id` for the next check. Reassess scope and consent under the [change rules](../SPEC.md#when-evidence-changes). A matching report alone cannot approve a review.

## One PR at a time

Use `python -X utf8 -B scripts/pr_workflow.py --workspace $workspace ACTION PR` with the relevant options below. Run `ACTION --help` for exact arguments. JSON files are UTF-8. Keep inputs and results under `review-materials/` and never submit a private directory to arc9.

| Action | What the agent supplies or receives |
| --- | --- |
| `screen` | The complete GitHub PR URL. Use [compact results](#compact-results). Add `--direct` only for a user-selected PR. An optional `--preferences` JSON object can set `min_age_hours`, `max_age_hours`, `allow_reviewed` and `waiting_limit`. |
| `discussion` | Read current discussion and related PRs using the [index or changes](#compact-results). The returned digest identifies the full snapshot in `.review-state/`. Check it for duplicates independently. |
| `session-start` | Repeat the screening options, then supply `--plan` and `--authorization` files after explicit consent. Include [`--selection ID`](#selection-evidence) when continuing from selection. |
| `status`, `plan-revise` | Resume from recorded facts. Revise only unissued slices. |
| `materials` | Supply `--slice`, an independent `--request` and a fresh `--output` file in `review-materials/`. The tool appends [solution tradeoff questions](../SPEC.md#choose-the-arc9-review) to the request within its scope. No model is called. |
| `arc9-settings` | Omit the PR argument. Read the installed runner's model, effort and tier without spending a call. |
| `arc9-run` | Supply `--slice` and the issued `--bundle` ID. Optionally set `--timeout-seconds` for this call (default 900). Reserves one attempt, runs arc9 and returns the private `response_path` and remaining count. |
| `renew` | Supply a new `--authorization` after a new user decision. Its cap is a total for this review. Past reservations still count. |
| `ingest` | Pass the issued slice and bundle, the arc9 `--result` file and a `--settlements` array of obligation IDs and evidence. |
| `no-finding`, `refer`, `finding` | Account for the accepted result by ID. Use `refer` to stop a security-only result without recording sensitive detail. Use `finding` with one or more `--obligation` IDs and a technical `--report`, even when public drafting is blocked. |
| `assess-comment` | For a static concern or a revised judgment, get the [first report](#first-report) with `--report FILE`. Omit the positional PR argument. |
| `brief`, `draft` | Check the [reader and decision](#before-writing) before writing. Then [preview the exact message](#ai-disclosure). Both commands take `--report FILE` without a positional PR argument. |
| `prepare`, `approve` | Prepare a replayed draft. Show it to the user. Only a separate, explicit approval of this exact message permits recording `--prepared` and `--user-event`. |
| `preflight`, `publish`, `reconcile` | Preflight replays and refreshes. Only `publish` sends a public PR comment. Reconcile uncertain delivery without another send. |
| `record-comment` | Verify and record the reviewer’s own published comment. See [manual comments](#manual-comments). |
| `dispose`, `complete`, `user-stop`, `screen-out` | Resolve an individual finding, check completion, record a user stop or record an early rejection. A stopped review is not complete. |

## Resume a stopped review

When the user asks to resume, read `status PR` and copy `review.current_session_id`. Run `session-resume PR --session ID` only for a user-stopped review with unfinished work. Reconcile uncertain delivery first. The command checks eligibility, both revisions and the changed files. It preserves the stop decision in the session history, the evidence and the spent call budget. It neither calls arc9 nor posts a comment.

If the snapshot changed, reassess the new revision separately. Refresh the discussion and related changes before acting on saved findings. Resuming grants no additional calls or publication permission.

## Assess an isolated run

Skip this assessment for tests the user explicitly requested and required pre-publication checks. For every other experiment at any review stage, including one suggested by arc9, apply [the three questions](../SPEC.md#before-proposing-or-starting-an-isolated-run) before proposing or starting it.

Run `assess-run PR --assessment review-materials/check.json` for one claim at a time. The reviewer supplies the judgments and supporting evidence. The command checks their combination offline without running tests, calling a model or changing tracking.

```json
{
  "pr": "https://github.com/example/project/pull/9",
  "path": "plausible",
  "trigger": "A supported cast may reuse an aggregate name after optimization.",
  "responsibility": "regression",
  "basis": "The new rewrite can introduce a second column with the same name.",
  "value": "actionable",
  "benefit": "The author can preserve unaliased queries by renaming the internal column.",
  "outcomes": {
    "Only the proposed version rejects the query and an alias restores it.": "comment",
    "Both versions return the expected rows.": "silent"
  }
}
```

Use `plausible` or `excluded` for the failure path, `regression`, `promised` or `unrelated` for responsibility, and `actionable` or `low` for value. Any dimension may be `unknown`. A credible regression hypothesis can qualify before a baseline comparison proves it. Use `promised` for a possible incomplete fix. On `clarify`, gather the missing evidence and reassess the claim before proceeding. On `skip`, drop the experiment. On `recommend`, discuss the smallest useful check. No result grants permission or settles a claim.

Start with the PR and outcomes. If every outcome leads to the same decision, the command skips this optional experiment without requiring more fields. Required verification before posting still applies.

## Record later runtime evidence

Use `supplement PR --slice SLICE --result RESULT --report review-materials/run.json` during an active review after ingesting the independent result. Copy the two full revisions, accepted result ID and relevant obligation IDs from `status PR`. You can attach a first runtime observation even when the original assessment already covered the check. Record only what the run established. Keep inputs and logs in the private workspace.

```json
{
  "base": "<base commit>",
  "head": "<head commit>",
  "result_id": "<accepted result ID>",
  "observations": [
    {"id": "count:success", "outcome": "matched", "evidence": "One input produced one row in both runs. See count.log."},
    {"id": "count:error", "outcome": "unverified", "evidence": "The run did not exercise retries."}
  ]
}
```

`matched` records the expected behavior. `reproduced` records an observed discrepancy. Both settle the named check. `unverified` keeps it pending and blocks completion. Supply a new file when more evidence arrives. The command records the report hash, time and observations separately from the original result. Repeating the same submission is safe. It spends no review calls and sends nothing.

Review the whole answer, record or resolve findings and run `complete PR` when ready. Completion preserves any outstanding reply. The first supplement upgrades older registries to at least workflow 2.4. Keep a backup before upgrading because older readers reject this format.

## First report

Use the [usefulness criteria](../SPEC.md#filtering-for-usefulness) at the first substantive report, before proposing a draft. `assess-value` decides whether to spend a review attempt and `assess-run` advises on running an experiment. Neither decides whether to speak.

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

Lead with the disposition and decisive reason. Only `pr_comment` supports drafting for this PR. `assess_issue` points to [separate investigation](../WORKFLOW-issue.md). `keep_private` stops the suggestion. `clarify` names missing evidence. None of these decisions spends quota, posts, closes the review or creates an obligation.

An incomplete assessment still allows a private observation. When policy prevents public drafting, `decision` stays `keep_private`. For ordinary findings, `value_decision` and `value_reason` preserve the independent judgment of usefulness. A more permissive report cannot override the original review authorization.

## Before writing

Use `brief --report FILE` without a positional PR argument before composing the body. Keep the assessed PR fields. Supply `kind` (`pr` or `issue`), `policy`, `evidence` and a private `brief`. Use `evidence.kind` of `static` or `tested` and name the supporting record in `evidence.basis`. For an issue, use its own policy, tested evidence, `head_commit` and one target (`repository` for a new issue or `issue` URL for a reply). Include observed results for a new issue or `evidence.files` for an existing issue. An example for a maintainer decision follows.

```json
{
  "brief": {
    "reader": "maintainers",
    "purpose": "project_decision",
    "decision": "Should the next release keep the current write format?",
    "tradeoff": "The reader fix also changes the default writer format.",
    "next_action": "If older readers must remain compatible, I can test an explicit write version."
  }
}
```

Choose the role `author`, `reporter`, `maintainers` or `contributors`. Choose `evidence` to inform a decision without requiring a reply, `offer` for a step you can take, or `project_decision` to ask maintainers about a `tradeoff`. Follow the returned guidance and [check the wording](../SPEC.md#decide-what-to-send). The agent judges the facts and actual wording. The program checks the supplied choices and evidence references.

Both steps reject a prewritten body. A preview and each direct preparation check for matching records in `.review-state/feedback/`. Keep the input fields in the later report. For a combined PR comment assess each claim and use the same brief for all. No identifier copying is required. Recheck changed facts or discussion before briefing again. Wording alone can reuse the brief but always requires approval of the new text.

## AI disclosure

After the [brief](#before-writing), add `body` and use `draft --report FILE` for a preview. Derive evidence from completed work. The preview cannot authorize delivery. Static reviews get a review-only footer. A verified PR replay adds testing credit. Verified issues credit analysis and testing.

For PRs, `prepare` renders the final footer in every report before approval. Show its returned draft. Run `approve` for that exact draft after consent, then `publish PR --finding ID`. The core reads the approved message, checks its evidence and discussion, records one attempt, posts through GitHub CLI and verifies the author, destination and full text. There is no transport selector or raw-body send command. Use the GitHub connector for reads only. After a 403, timeout or uncertain result, use `reconcile` without resending. A static preview does not waive existing reproduction requirements. Independent manual posts can still be registered without rewriting them.

To reply to an existing unassigned issue, use `issue-comment-prepare --report FILE`. Include the tested issue preview fields, its exact rendered `draft`, `evidence.files` (private material paths), the full `issue` URL, `head_commit`, `security` set to `non_security` and `duplicate_check`. Confirm policy compatibility and inspect the discussion, claims and related PRs. Check the returned destination, account and text against the user's approval. Use `issue-comment-publish --report FILE --prepared ID --user-event REFERENCE` only with that approval. It rechecks the snapshot, evidence hashes and cooldown, then verifies the posted comment. Inspect GitHub and the private `.review-state/issue-comments/` record if delivery is uncertain. Never retry blindly.

For new GitHub issues use `issue-prepare --report FILE` with the checked `repository` (owner/name), `title`, `body`, `security` (`non_security`), `duplicate_check`, `policy`, `head_commit` (default branch), and the same `verification` object with isolated replay as for a PR. Show the exact destination, title and body. After separate explicit approval, recheck the project rules and duplicates. Use `issue-publish --report FILE --prepared ID --user-event REFERENCE`. It repeats the replay, checks the revision, records the attempt and reads the posted issue back. After an uncertain result inspect the account and destination before any further action. Keep the attempt under `.review-state/issues/` and never retry blindly.

Only when the project requires naming a tool or model, add `"disclosure": {"source": "policy URL", "requirement": "name the tool", "tool": "OpenAI Codex"}` to `policy` before approval. The core inserts the name into its fixed line. If another format is mandatory, stop until supported. Old drafts with missing, hidden, duplicate or inconsistent footers need fresh preparation and approval. Never work around a failed check with a raw API request, direct plugin post or ad hoc script.

### Delivery recovery

Run `pending-deliveries` offline to find unresolved destinations, accounts and prepared IDs. Use the same `pr_workflow.py --workspace WORKSPACE` prefix as for publication. These commands never post.

| Original action | Check after a timeout or interrupted readback |
| --- | --- |
| PR review comment | `reconcile PR_URL` |
| New issue | `issue-reconcile --prepared ID` |
| Evidence on an existing issue | `issue-comment-reconcile --prepared ID` |

Recovery checks the recorded author, destination, exact message (allowing CRLF/LF differences) and issue title where applicable. It accepts one matching permalink. No match, multiple matches or a failed lookup leave the attempt pending. Check again later. Older issue attempts use the same commands.

Only with independent evidence that GitHub did not accept the write and explicit user confirmation, add `--not-sent EVIDENCE --user-event REFERENCE` to the check. An empty search alone is insufficient. A matching delivery blocks cancellation. Confirmed non-delivery releases the reservation and retires the approval. Prepare the message again and obtain fresh approval before another send. Ordinary community chat stays outside this workflow.

## Findings and comments

Use the [publication criteria](../SPEC.md#publication-and-follow-up) to decide what to prepare and when approval applies.

Record each observation with `finding PR --slice SLICE --result RESULT --obligation ID --report FILE`. The report identifies `pr_url`, `base_commit`, `head_commit`, `security` (`non_security`) and `security_basis`. Describe the `trigger`, `usage_evidence`, `expectation_basis`, `impact`, `attribution` and `attribution_basis`. Keep distinct `verification.expected` and `verification.result` values in the JSON types returned by the replay. A count of `0` is valid. Set `verification.confirmation_basis` only when independent evidence establishes the discrepancy. Keep that evidence in the private workspace.

Use `dispose PR --finding ID --disposition kept_private` if the review ends there. Use `no-finding` only when there is no technical finding. Use `refer` for a security-only referral.

After the [first report](#first-report) and [brief](#before-writing), include the exact preview in `comment.draft`, the fenced example in `comment.snippet` and the isolated replay in `verification.replay`. Use `prepare`. Keep the technical evidence unchanged. A revised plan, discussion or message does not create another observation. Each prepared version needs its own approval.

For a combined message use `prepare PR --finding A --report a.json --finding B --report b.json`. Pair IDs and reports in order. Each report supplies its own reproduction and justification, with the same full draft, policy and discussion. Show the entire message and every finding. Use the first ID with `--finding` for approval, preflight and publication of the whole message. Replacing or withdrawing any member cancels the shared draft. Recheck all remaining findings before preparing another message.

### Finding revisions

Use `status PR` to inspect `current_findings` across sessions. Each group gives the original and current IDs, session, source and version count. The underlying `findings` list preserves all observations. The first observation needs no extra flag. For another observation on this PR, add one of these options to [`finding`](#findings-and-comments).

| Situation | Additional arguments |
| --- | --- |
| Same failure with a clearer comparison or corrected attribution | `--revises CURRENT_ID --basis "The last row isolates the same failure"` |
| Same failure on another PR revision | Also supply `--previous-session SESSION_ID` for the earlier version |
| Independent problem | `--distinct --basis "The order still changes when the count is correct"` |

Check the evidence yourself. Never infer a relationship from matching text. An exact retry of the current observation creates no version. Keep each result linked to the observations it produced. Use `current_findings` for counts, including when another result revises the same problem. Unknown recording dates stay empty.

The returned `id` identifies this observation for preparation, delivery and disposition. `lineage.root_id` stays with the problem. Revising any member of an unsent comment retires the entire draft and its approval. Prepare the new version and obtain fresh approval. Resolve uncertain delivery first.

For a completed review, check both records and use `review_cases.py --workspace WORKSPACE link-revision PR --session SESSION_ID --previous OLD_ID --current NEW_ID --basis REASON`. Use `--previous-session` if the older version belongs to another session of this PR. Within a session, the earlier observation must be private or withdrawn and unposted. This records the link without reopening work or changing an existing message. See [format compatibility](../docs/setup.md#user-requested-update) before the first link.

## Manual comments

For active reviews, [check the whole answer](../WORKFLOW.md#check-the-whole-answer) before registration. Recording the last known open finding can complete the review even without `--close`. When the reviewer says they posted, read `discussion PR`, match the actual message to the reviewed issue and select its permalink. Use the returned `discussion_digest` and repeat `--finding` for each observation covered by this comment. One example after the common prefix is `record-comment PR --url LINK --discussion DIGEST --finding FIRST --finding SECOND --close`.

The command reads GitHub again and checks the account, destination and exact text, allowing line-ending differences. It never posts, requests approval, or runs a model. If delivery from an earlier tool attempt is uncertain, use `reconcile`. If several messages could match, obtain the correct link. Leave off `--close` for follow-up. Closing requires all remaining review work to be settled. A completed review can receive a later comment even without a matching finding ID. Repeating the same registration preserves the original record.

## arc9 handoff

Apply the [authorization requirements](../SPEC.md#one-review-one-authorization) to every attempt.

1. Run `python -X utf8 -B scripts/pr_workflow.py --workspace $workspace arc9-settings` before requesting approval. Pass `--arc9` with an absolute trusted skill path on settings, start, renewal and handoff commands for a nonstandard installation. Do not point it at reviewed code.
2. Present the terms and obtain the user's decision for one PR. Run `session-start` and `materials`. Check the pin, question and complete scope before sending.
3. Complete the [pre-spend value assessment](#pre-spend-review-value), then use `arc9-run PR --slice SLICE --bundle BUNDLE_ID` after the common command prefix. A fresh check verifies eligibility, revisions, discussion, value assessment, approval terms and installed runner settings. One attempt is saved before the exact checked packet is sent to the unmodified arc9 script in an empty directory. The script receives only the issued request and materials on standard input.
4. Inspect the answer at `response_path` in the workspace. Supply that path to `ingest --result` with the original PR, slice, bundle and a separate settlements file. A matching answer does not settle a question on its own. Decide how to handle the result before completing the review.

The default review deadline is 900 seconds. On Windows the bridge passes that deadline to arc9 and allows another 60 seconds for cleanup. On POSIX the bridge enforces the deadline on the process group. The selected duration is recorded with the reserved attempt. An invalid duration consumes no call. Increasing the duration never increases the approved call count.

After interruption, read `status` first. Each entry in `calls` counts, even without a verified answer. A managed entry with a `result_digest` identifies a saved response that can be checked and ingested without another call. In an active review, repeating the same ingestion with identical evidence returns the existing result. If a result is missing or unverified, keep the attempt spent. Never retry automatically. At the limit, stop and request fresh authorization before another attempt.

The older `reserve-call` command is for a manual handoff only. It checks the supplied `--settings` against the installed runner and consumes one attempt without launching a review. Do not combine it with `arc9-run`. Quota Karma cannot authenticate chat events or meter calls made outside its workflow.

### Pre-spend review value

Each review shortlist item and startup authorization needs `review_value`. Supply `pr`, full `base` and `head` revisions, nonempty `sources`, and these evidence-based explanations: `existing_evidence`, `gap`, `beneficiary`, `decision`, `check`, `cost`, `basis`. Set `unresolved` and `worth_cost` as booleans. Missing evidence defers; either false stops. These are agent judgments, not automatically verified facts. Submissions keep their separate demand assessment.

After startup, run `value-context PR`. Read its `evidence`, prior answer records and relevant local results. Write the assessment to a private JSON file, carrying the returned `snapshot`, `answers` and `calls_seen` values for the evidence actually read. Then run `assess-value PR --assessment FILE`. Registration verifies those references instead of refreshing an old judgment. A stopped assessment replaces any previous approval. Both `arc9-run` and `reserve-call` recheck the references before spending. Changed discussion, an attempt, a recorded answer, ingestion or plan change requires reassessment. Renewing quota alone does not satisfy this gate. Existing sessions can use these commands without rewriting their historical records.

This gate asks whether independent review adds value. `assess-run` remains the separate decision about executing a particular runtime experiment.

The installed runner currently has no settings command. A disposable Python process stops its command builder before Codex starts and reads the selected options. Unknown settings block the handoff. The direct path checks the options again on return and validates the scope, omissions, materials, review contract and answer. This inspects the local launch settings. The service does not supply a billing receipt through this interface.

## Input contracts

- A plan has `slices`. Each requires an `id`, changed `paths`, optional `dependencies` with a path and role, and a `boundaries` object. Address `success`, `error`, `stale_state`, `alternate_key_or_variant` and `ordering` with a `decision` of `required` or `not_applicable` and a concrete `basis`. A revision must keep the same slice IDs. A slice with live issued materials or results cannot be revised.
- The grant records `pr`, `base`, `head`, `scope`, `user_event`, `max_calls`, `arc9` and `policy`. Use the exact `model`, `effort` and `tier` from `arc9-settings`. Policy has a `source`, `basis` and separate `review` and `comment` decisions. Only `allowed` and checked `silent` decisions pass their respective checks.
- Use [the offline workflow fixture](../tests/test_workflow.py) for the plan, settlement and report shapes. Its evidence is synthetic and cannot be used to authorize a real review. For a real comment, provide the observed trigger and impact, expectation, usage and attribution evidence, checked policy and latest discussion digest, reason to comment, an isolated replay definition and the exact draft with a fenced example and both outputs.
- `check_review_report.py` validates the proposed report against the active review without running Docker. `repro_runner.py` offers `preflight` and `verify`. Replay requires a local Docker image identified by its full ID and labeled `org.opencontainers.image.revision` with the reviewed commit. The command's last output line must be JSON with `expected` and `actual`. No image is pulled. On Windows without a native Docker CLI, the runner uses the default WSL account and distribution.

For ordinary use, follow [the review workflow](../WORKFLOW.md). Third-party project policies, semantic judgments and human decisions remain the agent's and user's responsibilities.
