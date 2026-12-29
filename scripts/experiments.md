# Experiments and supplemental evidence

## Assess an isolated run

Use the [experiment decision](../SPEC.md#before-proposing-or-starting-an-isolated-run) to determine whether an assessment is required.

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

When all outcomes imply the same decision, the command can return `skip` with just the PR and outcomes.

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

Continue with the [whole-answer check](../WORKFLOW.md#check-the-whole-answer). The first supplement upgrades older registries to at least workflow 2.4. Keep a backup before upgrading because older readers reject this format.

## Replay requirements

`check_review_report.py` validates the proposed report against the active review without running Docker. `repro_runner.py` offers `preflight` and `verify`. Replay requires a local Docker image identified by its full ID and labeled `org.opencontainers.image.revision` with the reviewed commit. The command's last output line must be JSON with `expected` and `actual`. No image is pulled. On Windows without a native Docker CLI, the runner uses the default WSL account and distribution.
