# Discovery and selection notes

## Before reading diffs

Use the [prior-work rule](../SPEC.md#picking-a-pr). The [candidate index](#browse-candidates-in-batches) flags existing reviews in `prior_reviews` by position. It preserves the original order, duplicates and full records. For a direct link, an external search or a missing flag, run `discovery-check PR` with the [usual workspace prefix](README.md#command-prefix). Use a canonical PR link when the search cannot identify the repository and number.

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

### Explore before ranking

Run `python -X utf8 -B scripts/shortlist.py --workspace $workspace --sources 0` to get the first rotating additions. Increase the round on later searches. The private `adoption` settings can supply `rotation` (lists of repository names, one pick per list per round), `demand_labels` (lowercase issue labels) and `candidate_limits` (maximum queued candidates per activity). Without groups, select sources by the [general strategy](../strategies/default.md). Respect the user's scope. Record actual queries, dates and pages. The suggested projects alone do not prove coverage.

Save this example as `review-materials/search-plan.json`. Use full search arrays with GitHub CLI fields `url,author,createdAt,updatedAt,labels` plus title and discussion counts. Use open unassigned issues and open non-draft PRs. Keep older requests for help in a separate search. Mark a pool complete only after all its planned searches succeeded without truncation. Order inputs consistently with the candidate index. Pool limits override private defaults for that run.

```json
{
  "viewer": "my-login",
  "round": 0,
  "pools": {
    "submit": {"inputs": ["review-materials/issues.json", "review-materials/help.json"], "complete": true, "limit": 20},
    "review": {"inputs": ["review-materials/prs.json"], "complete": true, "limit": 60}
  }
}
```

```powershell
python -X utf8 -B scripts/shortlist.py --workspace $workspace --input review-materials/search-plan.json --explore review-materials/round0.json --fetch
```

For one activity include just its pool. Supply the same PR `preferences` object at the top level as for screening. Set a pool's `previous` to the preceding exploration file to move previously queued, unchanged items behind fresh ones. This changes order only. An unchanged timestamp never replaces the prior-work check. Use a fresh output path.

Rows preserve one-based source positions, stage, status and reason. Pending rows need further checks. With `--fetch`, each GitHub read checks at most 15 PRs for author eligibility and independent reviews. Truncation or missing evidence requires the full screen. Without it the queue uses only local search fields. No exploration authorizes spending. Continue with the [comparison record](ranking.md#compare-a-shortlist).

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

### Selection evidence

For a passing candidate, use the `result_id` from `screen PR --compact` to capture the complete file list and discussion together. Use the returned `selection_id` as `$capture`. Record only facts checked against that snapshot.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace discussion $pr --compact --screen $screenId
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace selection-note $pr --selection $capture --fact goal "Count every row once." description --fact check "Compare empty row counts." file:count.py comment:7
```

Save the new `selection_id` as `$note` in the private selection record. Each `--fact NAME TEXT SOURCE [SOURCE ...]` names all sources needed for one fact.

- Use `base`, `head`, `title`, `description` or `author` for PR details. Use `scope` for paths and renames, `files` for the whole change or `file:PATH` for one file.
- Use a discussion ID or related PR URL for one record. Claims about absence or coverage need the whole `discussion` or `related` group. Check external issues and [project evidence](planning.md#project-evidence) separately.

Before planning from the note, run `selection-check`. At startup use the same note with the usual screening options, plan and authorization.

```powershell
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace selection-check $pr --selection $note
python -X utf8 -B scripts/pr_workflow.py --workspace $workspace session-start $pr --selection $note --plan $plan --authorization $grant
```

Both commands compare fresh evidence. A mismatch stops startup before opening a session. Read the report under `selection` on startup or directly from `selection-check`.

1. Inspect `changes` and `recheck`. Use [the discussion index](#compact-results) to read full changes or removed entries. Check whether additions affect any `reused` facts whose original sources still match.
2. After checking the differences, run `selection-note PR --selection CURRENT_ID --reviewed` with the report's `current_id`. Repeat `--fact` only for affected facts, even when their conclusion holds. Use `--drop NAME` for obsolete facts. If only `recheck` remains, update those facts without `--reviewed`.
3. Save the returned `selection_id` for the next check. Reassess scope and consent under the [change rules](../SPEC.md#when-evidence-changes). A matching report alone cannot approve a review.
