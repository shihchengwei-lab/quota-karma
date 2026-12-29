# Review one pull request

Start with the [scope and fixed rules](SPEC.md#scope). At each step read the linked requirements before acting. On resumption inspect the case first. If facts changed, apply [reassessment](SPEC.md#when-evidence-changes) and resume at the affected step. Resolve uncertain delivery before further posting.

If the user asks to continue a stopped review, [resume the current session](scripts/README.md#resume-a-stopped-review) before continuing its unfinished work. Check each saved finding against the latest discussion.

## Experiments at any stage

During initial inspection, independent review and follow-up, check [which runs require assessment](SPEC.md#before-proposing-or-starting-an-isolated-run). Skip the assessment for tests the user explicitly requested and required pre-publication checks.

For every other test, including one suggested by arc9, use [assess-run](scripts/README.md#assess-an-isolated-run) per claim before proposing or starting it. Explain which result could change the comment decision. On `skip`, drop the test. On `clarify`, resolve the gap and reassess. On `recommend`, choose the smallest decisive test.

For every run, confirm authorization, check disk space, warn about significant downloads, CPU or time, limit retries and run the pinned example in isolation. Test the setup too.

## 1. Choose and agree

At discovery, [check for repeats](scripts/README.md#before-reading-diffs) before reading diffs, including for a direct link or a search outside the core. Skip prior reviews in the new-work pool. For an existing case, surface only material changes under the existing follow-up rules. For a saved selection, carry forward unchanged facts and recheck affected ones. Then assess the value of any remaining work.

Apply [marginal review value](SPEC.md#marginal-review-value) before recommending a review. Keep an explicit unresolved question and cost justification; stop if no candidate clears the gate. Before each arc9 attempt, use [the value assessment](scripts/README.md#pre-spend-review-value) against current discussion and prior answers.

Check [project evidence](SPEC.md#reusing-project-evidence) and apply [AI workflow compatibility](SPEC.md#ai-workflow-compatibility) before recommending a candidate or requesting model quota. Use the [same candidate assessment](scripts/README.md#candidate-policy) at planning, screening and startup while its evidence holds. Skip candidates that require additional personal work in automatic discovery, even if private AI review is permitted. Continue with the next candidate.

1. Apply [planning](SPEC.md#contribution-planning). If the contributor uses a commitments list, refresh it and [plan offline](scripts/README.md#plan-the-next-step-offline) before discovery and again for the candidate. Resolve missing or stale context with the contributor, including external work when only the registry is available.
2. Apply [selection rules](SPEC.md#picking-a-pr) using the private strategy or [general discovery](strategies/default.md). For discovery, [browse the full candidate pool in batches](scripts/README.md#browse-candidates-in-batches). Continue across batches in strategy order when candidates fail. For general discovery, record the search breadth and why this candidate came first in the private selection note. Inspect comparable external PRs. Cover the official contribution guide, AI policy, templates, review guidance, PR instructions and private reporting route. Save sources, dates and any verified policy silence privately.
3. For an open-ended next task, [compare both shortlists](scripts/README.md#compare-a-shortlist). Search open needs and open PRs in the same scope, even when the last task was a review. Record both searches. If one finalist fails final checks, remove it and rerank. For a submission, verify that the issue is still unclaimed, wanted and suitable for an external patch. Present the proposed change and smallest test, then stop for authorization. Continue with PR screening only for a review. Skip the cross-activity comparison for an explicit activity or target.
4. [Screen the PR](scripts/README.md#one-pr-at-a-time). For a passing candidate, [capture selection evidence](scripts/README.md#selection-evidence) while reading the discussion. Use [compact results](scripts/README.md#compact-results) to retrieve the complete description and relevant discussion. Check linked issues, related fixes and case history. Resume existing work instead of opening a duplicate. Record verified facts and their sources in the private selection note before recommending the PR.
5. For planning or selection alone, report the result and stop. For a review, explain the recommendation. Read the installed settings via the [arc9 handoff](scripts/README.md#arc9-handoff). Present the [review terms](SPEC.md#one-review-one-authorization), wait for explicit approval and record its genuine reference.

## 2. Check independently

On return from selection, [compare the saved evidence](scripts/README.md#selection-evidence) before relying on it for the plan. Revisit only changed sources, affected conclusions and missing evidence. Resolve differences before starting. Pass the checked selection ID to `session-start` for a final comparison. For older selections without a record, verify the missing inputs directly.

At startup, pin the base and head revisions. Use the changed paths at those revisions, including old and new names, to recheck [project evidence](SPEC.md#reusing-project-evidence). Recheck eligibility and workload. Apply [review responsibilities](SPEC.md#review-responsibilities) to the [coverage plan](scripts/README.md#input-contracts). Use the [arc9 criteria](SPEC.md#choose-the-arc9-review) to choose the primary question. For each slice explain which successes, failures, stale states, variants and orderings apply. Record applicable questions as obligations.

Before fixing the plan, compare where the old and new paths stop. If an operation can now proceed further, search the project's issues and fixes for the next step by behavior, component or error text, including reports that never link to the PR. Check whether a supported combination reaches that step. Use the relevant evidence to choose dependencies and a question under the [independent review criteria](SPEC.md#choose-the-arc9-review). During verification, distinguish an existing defect from a change that newly exposes it to working callers.

If a slice cannot fit, [replan within the tool limits](scripts/README.md#input-contracts). If complete coverage is impossible under the current plan and authorization, stop and explain why. Never truncate or silently expand the scope.

Inspect the issued material. Follow the [handoff](scripts/README.md#arc9-handoff) once per approved attempt. Read the saved answer, settle only supported obligations and leave unverified claims open for step 3. Stop public handling of security concerns immediately. Use `refer` for a security-only result. For an authorized second perspective compare material digests and the final “Shared review criteria” block. Only the independent question should change.

<a name="3-decide-what-helps"></a>

## 3. Verify each finding

Treat the answer as a hypothesis. Refresh [discussion](scripts/README.md#compact-results), linked issues and related fixes for each claim. Set aside resolved or duplicate points before running experiments. Apply the [evidence checks](SPEC.md#independent-review-and-verification).

### Check the whole answer

When a later run resolves an open question, [append its observations](scripts/README.md#record-later-runtime-evidence) to the accepted result. Keep untested behavior pending. Completing a review leaves any outstanding reply in tracking.

One finding can make a whole answer appear settled. Before an action could complete an active review, compare the saved answers with the registry. Record every verified finding, including those outside the message. If a claim remains unchecked or an answer is missing, defer that action, explain the gap and continue independent checks. Never resend to recover missing records.

After checking the claims, [classify each result](scripts/README.md#one-pr-at-a-time). Use `no-finding` only when no finding remains and no question about that result is pending. Save the rerunnable example and [record each observation](scripts/README.md#findings-and-comments) privately.

Check `status` before adding to an existing PR. Compare the new observation with [current findings](scripts/README.md#finding-revisions), including those from earlier revisions. Record the relationship from the evidence. If it remains unclear, resolve it before counting a new problem. Explain which findings changed and which are new.

In the first report to the user, apply the [usefulness criteria](SPEC.md#filtering-for-usefulness) using the [first report](scripts/README.md#first-report) from `finding` or `no-finding`. For a static concern or changed judgment, use `assess-comment`. Explain any disagreement with arc9 that affects the decision. Continue with independent questions. Route a worthwhile existing problem to [issue assessment](WORKFLOW-issue.md) without drafting a PR comment.

<a name="4-verify-and-obtain-approval"></a>

## 4. Prepare and deliver

For new drafts, run [brief](scripts/README.md#before-writing) before writing any prose. Confirm the [reader, decision and next step](SPEC.md#decide-what-to-send) from available context. Use the returned guidance when composing the body. Reassess changed evidence or audience before revising.

Write the body only. Use the [disclosure commands](scripts/README.md#ai-disclosure) for the first preview and every revision. Show the final prepared bytes including the footer before approval. Use the GitHub connector for queries only. Send approved PR comments through `publish` and approved issues through `issue-publish`. Both use GitHub CLI internally. Stop on a failed check. If delivery is uncertain, verify the existing attempt without switching transports.

Apply the [message and approval requirements](SPEC.md#publication-and-follow-up). For active reviews, [check the whole answer](#check-the-whole-answer) first. If delivery is uncertain, preserve the pending attempt and reconcile without resending. Otherwise, for a personal post, [register the verified message](scripts/README.md#manual-comments), finish outstanding work and apply the [manual closure exception](SPEC.md#close-the-review) if requested. In either case skip the send path.

For a new message, recheck permission, usefulness and duplicates for each point. Prepare the [draft](PR-comment-template.md) and inspect each replay. Check the [speaker and recipients](SPEC.md#decide-what-to-send). Include these checks in any [authorized arc9 draft review](SPEC.md#choose-the-arc9-review) within the [call limit](SPEC.md#one-review-one-authorization). Explain the draft in the reviewer's language. Use an example or invite a restatement if needed. No quiz is required.

Show the full text and destination. After explicit approval, refresh the target, discussion and related fixes. Recheck [current project policy](SPEC.md#reusing-project-evidence), disclosure, duplicates and [value](SPEC.md#filtering-for-usefulness) for each point before sending. Stop if any check fails. Run the [delivery checks](scripts/README.md#one-pr-at-a-time). Send only if they pass, then confirm delivery.

## 5. Finish and follow up

Classify the author's response using the [counting rules](docs/statistics.md#counting-rules). Check the particular change before crediting adoption. If one comment covers several findings, assign responses only where the evidence identifies the finding.

Apply the [closure criteria](SPEC.md#close-the-review). [Check the whole answer](#check-the-whole-answer), record remaining [dispositions](scripts/README.md#one-pr-at-a-time) and check completion. Update the registry and rebuild the lists. Preserve user files and evidence needed by open questions. Stop after this PR.

For a reply check, revisit the relevant discussions and changes, update who acts next and archive eligible cases. Before adding acceptance testing or merge tracking, apply the [follow-up basis requirement](SPEC.md#close-the-review); a fix announcement does not create a reviewer obligation. For a misleading claim, reassess the evidence and seek approval for the exact correction under step 4. The tool cannot prepare a new comment in a completed session. Explain that limit and keep the correction pending until a permitted route is available.
