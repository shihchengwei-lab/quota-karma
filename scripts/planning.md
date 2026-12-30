# Workload and project policy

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

Use [compact results](discovery.md#compact-results) to inspect current work and prior feedback. Comment registration times can be missing or later than posting. Check linked discussions before inferring recency or outstanding pressure. History alone adds no waiting PRs. If `candidate_contact` identifies an external entry for this PR, reconcile its scope and ownership before starting a new review. Never discard an outstanding obligation to pass screening.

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

### Current issue demand

The optional positive integer `demand_days` in the private `adoption` block enables [current demand screening](../SPEC.md#current-issue-demand) in both plan and shortlist. Omitting it preserves the previous workflow. Include `demand` alongside `issue` and `policy` in the candidate file. Use the issue's original creation time with timezone. New exploration snapshots supply it to shortlist automatically. A supplied time must agree.

```json
{"demand":{"createdAt":"2020-01-01T00:00:00Z","signals":[
  {"kind":"user_impact","createdAt":"2026-12-01T00:00:00Z",
   "author":{"__typename":"User","login":"reader"},
   "url":"https://github.com/example/lib/issues/10#issuecomment-123",
   "basis":"A downstream team still has to rewrite every export to avoid losing rows."}
]}}
```

Read the original discussion and linked reports. Classify evidence as `user_impact` or `maintainer_request` only after verifying the author, role, relevance and concrete need. The tool checks structured evidence offline and cannot verify your interpretation. Use `signals: []` after checking and finding none. Omit signals when the check is outstanding. For the window use elapsed UTC days, including the cutoff and excluding the exact lower boundary.

### Candidate policy

For new work, use [current project evidence](#project-evidence) to [classify the fit](../SPEC.md#ai-workflow-compatibility) for this candidate. Pass the same workspace file to `plan --candidate URL --policy FILE` and `screen URL --policy FILE`. Use `issue` instead of `pr` for issue planning. Copy the checked `policy` into the matching `session-start` authorization. The commands enforce that decision and check the candidate, evidence and permissions. They do not infer project rules from prose.

Record `source`, `basis`, `compatibility`, `review` and `comment`. For new issue-backed submissions include `submit` in the policy object. Missing, unknown or blocked submission permission defers the proposal before sampling. PR reviews do not require submission permission. Use `allowed` for explicit permission or `silent` after checking the rules and finding no restriction on that activity. See the [direct private review exception](../SPEC.md#ai-workflow-compatibility) when public comment is blocked.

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

This example yields `defer` and `valid: false` in automatic discovery. See [AI workflow compatibility](../SPEC.md#ai-workflow-compatibility) for the decision. Inventory and existing follow-ups need no new candidate file.
