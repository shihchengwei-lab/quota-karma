# Running the shared core locally

These commands are for development and for the Codex agent. Use Python 3.11 or newer. The core and its offline tests use the standard library.

For an installation, start with [the setup guide](../docs/setup.md). Run `python -X utf8 -B scripts/setup.py paths` to see suggested directories and `python -X utf8 -B scripts/setup.py doctor` to check the environment. Use `setup.py ACTION --workspace ABSOLUTE_PATH` for setup and update commands. Review commands take the workspace argument **before** the action.

## Command prefix

Run `python -X utf8 -B scripts/pr_workflow.py --workspace $workspace ACTION` from the core root. Add the PR URL only when the action takes one. Use `ACTION --help` for exact arguments. JSON inputs are UTF-8. Keep inputs and results under `review-materials/`. Never submit a private directory to arc9.

Other file arguments resolve inside the named workspace regardless of the current directory. Run scripts using their absolute core paths when working elsewhere. The program writes no cases to the checkout. Keep shell transcripts and any redirected output private too.

## Command index

Choose the [current task](../WORKFLOW.md) first. Open just the named command section. The links below preserve the earlier guide anchors.

- **Discovery and selection notes** · <a name="before-reading-diffs"></a>[Before reading diffs](discovery.md#before-reading-diffs) · <a name="browse-candidates-in-batches"></a>[Browse candidates in batches](discovery.md#browse-candidates-in-batches) · <a name="compact-results"></a>[Compact results](discovery.md#compact-results) · <a name="selection-evidence"></a>[Selection evidence](discovery.md#selection-evidence)
- **Workload and project policy** · <a name="plan-the-next-step-offline"></a>[Plan the next step offline](planning.md#plan-the-next-step-offline) · <a name="project-evidence"></a>[Project evidence](planning.md#project-evidence) · <a name="candidate-policy"></a>[Candidate policy](planning.md#candidate-policy)
- **Compare candidates** · <a name="compare-a-shortlist"></a>[Compare a shortlist](ranking.md#compare-a-shortlist)
- **Contact limits** · <a name="optional-contact-cooldown"></a>[Optional contact cooldown](contacts.md#optional-contact-cooldown)
- **Review sessions** · <a name="one-pr-at-a-time"></a>[One PR at a time](session.md#one-pr-at-a-time) · <a name="resume-a-stopped-review"></a>[Resume a stopped review](session.md#resume-a-stopped-review) · <a name="input-contracts"></a>[Input contracts](session.md#input-contracts)
- **Independent review** · <a name="arc9-handoff"></a>[arc9 handoff](arc9.md#arc9-handoff) · <a name="pre-spend-review-value"></a>[Pre-spend review value](arc9.md#pre-spend-review-value)
- **Experiments and supplemental evidence** · <a name="assess-an-isolated-run"></a>[Assess an isolated run](experiments.md#assess-an-isolated-run) · <a name="record-later-runtime-evidence"></a>[Record later runtime evidence](experiments.md#record-later-runtime-evidence)
- **Record and report findings** · <a name="first-report"></a>[First report](findings.md#first-report) · <a name="findings-and-comments"></a>[Findings and comments](findings.md#findings-and-comments) · <a name="finding-revisions"></a>[Finding revisions](findings.md#finding-revisions)
- **Draft and send approved messages** · <a name="before-writing"></a>[Before writing](drafts.md#before-writing) · <a name="ai-disclosure"></a>[AI disclosure](drafts.md#ai-disclosure)
- **Recover or record delivery** · <a name="delivery-recovery"></a>[Delivery recovery](delivery.md#delivery-recovery) · <a name="manual-comments"></a>[Manual comments](delivery.md#manual-comments)
- **Case tracking and completion** · <a name="follow-up-responsibility"></a>[Follow-up responsibility](follow-up.md#follow-up-responsibility)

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
