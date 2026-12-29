# Independent review

## arc9 handoff

Apply the [authorization requirements](../SPEC.md#one-review-one-authorization) to every attempt. For `materials` pass `--slice`, an independent `--request` and a fresh `--output` in `review-materials/`. The supplied request is extended with [review questions](../SPEC.md#choose-the-arc9-review). Issuing materials costs no call.

1. Run `python -X utf8 -B scripts/pr_workflow.py --workspace $workspace arc9-settings` before requesting approval. Pass `--arc9` with an absolute trusted skill path on settings, start, renewal and handoff commands for a nonstandard installation. Do not point it at reviewed code.
2. Present the terms and obtain the user's decision for one PR. Run `session-start` and `materials`. Check the pin, question and complete scope before sending.
3. Complete the [pre-spend value assessment](#pre-spend-review-value), then use `arc9-run PR --slice SLICE --bundle BUNDLE_ID` after the [common command prefix](README.md#command-prefix). Use `--timeout-seconds` for a per-call deadline. A fresh check verifies eligibility, revisions, discussion, value assessment, approval terms and installed runner settings. One attempt is saved before the exact checked packet is sent to the unmodified arc9 script in an empty directory. The script receives only the issued request and materials on standard input.
4. Inspect the answer at `response_path` in the workspace. Supply that path to `ingest --result` with the original PR, slice, bundle and a separate settlements file. A matching answer does not settle a question on its own. Decide how to handle the result before completing the review.

The default review deadline is 900 seconds. On Windows the bridge passes that deadline to arc9 and allows another 60 seconds for cleanup. On POSIX the bridge enforces the deadline on the process group. The selected duration is recorded with the reserved attempt. An invalid duration consumes no call. Increasing the duration never increases the approved call count.

After interruption, read `status` first. Each entry in `calls` counts, even without a verified answer. A managed entry with a `result_digest` identifies a saved response that can be checked and ingested without another call. In an active review, repeating the same ingestion with identical evidence returns the existing result. If a result is missing or unverified, keep the attempt spent. Never retry automatically. At the limit, stop and request fresh authorization before another attempt.

The older `reserve-call` command is for a manual handoff only. It checks the supplied `--settings` against the installed runner and consumes one attempt without launching a review. Do not combine it with `arc9-run`. Quota Karma cannot authenticate chat events or meter calls made outside its workflow.

### Pre-spend review value

Use the [review value fields](session.md#review-value-fields) with the following evidence references for each attempt.

After startup, run `value-context PR`. Read its `evidence`, prior answer records and relevant local results. Write the assessment to a private JSON file, carrying the returned `snapshot`, `answers` and `calls_seen` values for the evidence actually read. Then run `assess-value PR --assessment FILE`. Registration verifies those references instead of refreshing an old judgment. A stopped assessment replaces any previous approval. Both `arc9-run` and `reserve-call` recheck the references before spending. Changed discussion, an attempt, a recorded answer, ingestion or plan change requires reassessment. Renewing quota alone does not satisfy this gate. Existing sessions can use these commands without rewriting their historical records.

This gate asks whether independent review adds value. `assess-run` remains the separate decision about executing a particular runtime experiment.

The installed runner currently has no settings command. A disposable Python process stops its command builder before Codex starts and reads the selected options. Unknown settings block the handoff. The direct path checks the options again on return and validates the scope, omissions, materials, review contract and answer. This inspects the local launch settings. The service does not supply a billing receipt through this interface.
