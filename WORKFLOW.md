# Review one pull request

Choose the current task below. Use the linked decision rule and the command section for the operation you actually need. Stop when the requested deliverable is ready. On resumption inspect `status` and apply [changed evidence](SPEC.md#when-evidence-changes). For a pending delivery go straight to [recovery](scripts/delivery.md#delivery-recovery).

## Experiments at any stage

Use the [three questions and exceptions](SPEC.md#before-proposing-or-starting-an-isolated-run) to decide when to run [assess-run](scripts/experiments.md#assess-an-isolated-run). Explain what result could change the decision. Check disk space and test the setup too. Warn about significant downloads, CPU or time and limit retries.

## 1. Choose and agree

1. Apply [planning](SPEC.md#contribution-planning). Refresh commitments and [check capacity](scripts/planning.md#plan-the-next-step-offline) before discovery and again for the candidate. Resolve missing context, including external work when only registry data exists. Stop here for planning alone.
2. Use [defaults and overrides](SPEC.md#defaults-and-overrides) to choose the search scope. For discovery use the selected [strategy](strategies/default.md) and [batches](scripts/discovery.md#browse-candidates-in-batches). Use the [exploration queue](scripts/discovery.md#explore-before-ranking) before individual screening. Continue across batches when candidates fail, within the recorded budget. Record breadth and reasons privately. For a named PR go directly to the candidate checks.
3. For a PR apply the [prior-work rule](SPEC.md#picking-a-pr) using [discovery-check](scripts/discovery.md#before-reading-diffs). Resume existing cases through [follow-up](#5-finish-and-follow-up). For new work inspect comparable external PRs and the official contribution, AI and review guidance. Save sources, dates and verified policy silence privately. Check [project evidence](SPEC.md#reusing-project-evidence), including templates and the private reporting route. Match the [AI rules](SPEC.md#ai-workflow-compatibility) against actual contributor duties. Save the [candidate assessment](scripts/planning.md#candidate-policy) and check [contacts](scripts/contacts.md#optional-contact-cooldown).
4. For a proposed submission verify that the issue is wanted, unclaimed and open to an external patch. For a review, [screen](scripts/session.md#one-pr-at-a-time), capture [selection evidence](scripts/discovery.md#selection-evidence) and apply [marginal review value](SPEC.md#marginal-review-value). Inspect linked issues, related fixes and discussion. Record verified facts and sources.
5. For discovery [compare the eligible candidates](scripts/ranking.md#compare-a-shortlist). If a finalist fails a final check, remove it and rerank. Explain the recommendation and smallest check. Stop for selection alone or an issue-backed proposal.
6. For a review request, read [installed settings](scripts/arc9.md#arc9-handoff) and obtain [authorization](SPEC.md#one-review-one-authorization).

## 2. Check independently

On return from selection, [compare the saved evidence](scripts/discovery.md#selection-evidence) under the [reuse rules](SPEC.md#when-evidence-changes). Verify missing inputs directly. Recheck eligibility, workload and guidance for both old and new paths. For a user-stopped review use [resume](scripts/session.md#resume-a-stopped-review).

Before fixing the plan, compare where the old and new paths stop. If an operation can now proceed further, search the project's issues and fixes for the next step by behavior, component or error text, including reports that never link to the PR. Check whether a supported combination reaches that step. Use the relevant evidence to choose dependencies and a question under the [independent review criteria](SPEC.md#choose-the-arc9-review). During verification, distinguish an existing defect from a change that newly exposes it to working callers.

Apply [review responsibilities](SPEC.md#review-responsibilities) and [coverage requirements](SPEC.md#independent-review-and-verification) to the [plan and grant](scripts/session.md#input-contracts). Pin base and head at startup. Record applicable boundary checks as obligations. Start with the checked selection ID where available. If full coverage cannot fit the authorization, stop and explain the gap.

Inspect issued materials. Use the [handoff](scripts/arc9.md#arc9-handoff) for each authorized attempt, including the [value check](scripts/arc9.md#pre-spend-review-value). For an authorized second perspective compare material digests and the final “Shared review criteria” block. Only the independent question should change.

<a name="3-decide-what-helps"></a>

## 3. Verify each finding

Refresh discussion, linked issues and related fixes for each claim. Set aside duplicates and resolved points. Apply [verification](SPEC.md#independent-review-and-verification) and, when needed, [experiment checks](#experiments-at-any-stage). Append [later observations](scripts/experiments.md#record-later-runtime-evidence) to the accepted result.

### Check the whole answer

Apply [full claim coverage](SPEC.md#independent-review-and-verification) by comparing all saved answers with the registry before completing an active review. Record every verified finding, including those outside the message. If a claim remains unchecked or an answer is missing, defer that action, explain the gap and continue independent checks.

Inspect `status` and use the [identity rule](SPEC.md#when-evidence-changes) before recording [findings](scripts/findings.md#findings-and-comments) or [revisions](scripts/findings.md#finding-revisions). Keep rerunnable examples privately. Leave unresolved questions open.

Apply [usefulness](SPEC.md#filtering-for-usefulness) to the [first report](scripts/findings.md#first-report). Explain any disagreement with arc9 that changes the decision. For a useful pre-existing problem outside the PR's promise, follow [issue assessment](WORKFLOW-issue.md).

<a name="4-verify-and-obtain-approval"></a>

## 4. Prepare and deliver

For a message already posted by the reviewer, use [manual registration](scripts/delivery.md#manual-comments) and skip drafting and sending. For uncertain delivery use [recovery](scripts/delivery.md#delivery-recovery).

For a new draft apply [message criteria](SPEC.md#decide-what-to-send) and check the [brief](scripts/drafts.md#before-writing). Use the [PR example](PR-comment-template.md) only for a PR. Check the speaker and recipients in any authorized [draft review](SPEC.md#choose-the-arc9-review). Explain the draft in the reviewer's language. Use an example or invite a restatement if needed. No quiz is required.

Apply [approval and delivery](SPEC.md#approve-and-verify-delivery) to the [rendered preview](scripts/drafts.md#ai-disclosure). Stop for draft-only requests. For publication [check the whole answer](#check-the-whole-answer) on active reviews. After approval refresh [policy](SPEC.md#reusing-project-evidence), target, discussion, related fixes, duplicates, [contacts](scripts/contacts.md#optional-contact-cooldown) and [usefulness](SPEC.md#filtering-for-usefulness) for each point. Use only the matching delivery command. Stop on failed checks.

## 5. Finish and follow up

For a reply check, inspect the relevant discussion and changes. Apply the [counting rules](docs/statistics.md#counting-rules) to the specific response. For a misleading claim, reassess evidence and seek approval for the exact correction. A completed session cannot prepare a new comment. Explain the limitation and keep the correction pending until a permitted route is available.

Use [closure and follow-up criteria](SPEC.md#close-the-review) and [record responsibility](scripts/follow-up.md#follow-up-responsibility). For active work first [check the whole answer](#check-the-whole-answer). Preserve evidence needed by open questions. Stop after this PR.
