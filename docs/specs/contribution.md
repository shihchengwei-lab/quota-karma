# Contribution Mode

[Proposal status and release scope](../../SPEC.md#contribution-mode-planned) · [Product principles](../../SPEC.md#product-principles)

This mode would help a contributor answer one open question in an existing issue or prepare one PR. Record issue contributions, authored PRs and reviews of others' PRs separately. Link related work without counting an issue reply as a PR or a review.

## Choose work the project wants

Start with a concrete, maintainer-backed request. By default, leave `good first issue` tasks for newcomers, even when they also carry `help wanted`. Contributors looking for a first issue can opt in.

Apply the [activity and policy checks](../../SPEC.md#picking-a-pr) to the target project. Read the issue discussion, linked decisions and recent changes on the default branch. Check for informal claims, open PRs, shipped fixes and plans to retire the affected feature. If only part of a request remains, assess that part on its own.

Before recommending an issue, check the entire proposed workflow against the project's rules and the contributor's abilities. Include public claims, research, implementation, tests, documentation, commit messages, PR descriptions, disclosure, signatures and replies. A contributor who can verify a guide may still be unable to perform a required personal code review. Skip work that depends on an obligation the contributor cannot meet.

Answer three questions in plain language before recommending work.

1. **Who still needs this?** Cite dated evidence specific to the request. For an older issue, look for fresh evidence such as a renewed request from a maintainer, recurring user reports or a current project rule that the affected example still violates. An open issue, a `help wanted` label, a TODO or activity elsewhere in the project is insufficient on its own.
2. **What would improve?** Describe a concrete problem and how to verify the improvement. Examples include a documented command that fails on a supported version, a recurring test failure or a test that misses a known regression.
3. **Is it worth the maintainer's time?** Weigh the expected benefit against the work of reviewing, verifying and maintaining the change. Prefer a focused change with a clear acceptance check. Skip work that requires reopening a design decision or expanding guidance for a retiring feature unless there is a current need for it.

For example, an old request to replace copied examples may still be worthwhile if today's guide calls for tested examples and the published snippet has drifted. A working example for a feature being phased out offers little benefit without evidence that users still need it.

If the evidence is weak, skip the candidate without asking maintainers to justify its priority. If nothing qualifies, stop or offer to return to PR review. Switching tasks requires a new decision.

## Choose what to contribute

Distinguish the reporter's original scenario from the project's wider needs. What does the thread already establish? What decision is still open? What evidence can this contributor add that would change it?

Choose the smallest useful result. A minimal reproduction, independent measurement, diagnosis, comparison of tested options or PR can each stand alone. If someone is implementing a fix, respect their scope. An unmeasured compatibility risk may still warrant an independent test. If the thread already answers the question, stop without posting.

## Choose what one PR should deliver

Map the issue's acceptance criteria to the proposed PR. Split the work only when maintainers can verify and merge each part independently and users benefit even if no follow-up ships. Keep changes together when they must land together to preserve correct behavior. Include the tests for each change in the same PR.

For a partial contribution, state which criteria it meets and what remains open. Link the issue without closing it. For example, speeding up a version query can stand alone if switching versions still works unchanged.

## Agree on scope before starting

Explain the problem, intended result, limits and cost in plain language. Wait for the contributor to choose the work. If the project asks for a claim, obtain approval for the exact message and verify delivery before starting. Reassess demand and maintenance cost if investigation reveals a different problem or changes the scope.

## Prepare and verify one contribution

Investigate or prepare the agreed change in isolation. Pin the revisions and record the environment, steps, expected and observed results. Identify what ran directly and what a simulator, injected fault or test double supplied.

| Work | Evidence to bring to the contributor |
| --- | --- |
| Reproduce or diagnose | Identify the trigger and a nearby control. To attribute an incident, match the observed path to evidence from the affected environment. When a related PR exists, distinguish the reported version and current default branch from the PR's base and head. |
| Compare options | Test the original workload and relevant compatibility constraints on the same baseline. Say which options can stand alone, compete or work together. Measure the combination before claiming a combined benefit. |
| Improve tests | Show which behavior the test protects, what unnecessary dependency or coverage gap it removes and which assertions still hold. |
| Fix a bug | Reproduce it on a pinned baseline, explain the cause and run the same case plus regression checks against the change. |
| Improve performance | Estimate how much work can be avoided. Compare the same workloads on a pinned baseline and the proposed change, verify equivalent results and report slowdowns alongside gains. |
| Improve technical documentation | Verify the instructions or example against the relevant version. Check the rendered page and links. Separate local observations from untested environments. |

For performance work, measure a typical workload, one that should benefit and a control with no work to eliminate. For example, if a query loads plugins twice, count duplicate loads and time the whole query with some, all and none of the plugins affected. Record the environment, repetitions and absolute timings. Distinguish the estimated savings from the measured improvement.

Report component timings separately from the complete user operation. A faster inner loop can leave the reported workload unchanged. Distinguish configured limits from observed counts.

When changing shared logic, identify other callers and check the behavior they rely on. A diagnostic command may need fresh plugin instances even when reusing them produces identical output. Verify that behavior directly.

## Decide what the evidence supports

A reproduction establishes a failure under the tested conditions. A control showing that a propagated error prevents deletion supports a proposed fix. Only rerunning the failure against the actual patch and checking legitimate deletion can establish that the patch fixes that path while preserving cleanup. Merge readiness also depends on compatibility, regression checks and project requirements.

An issue reply can be ready while the incident cause or fix remains open. State what is known, what is uncertain, what observation would distinguish the explanations and how it would change the next step. If only the reporter can check, ask for the smallest useful observation, such as the order of two redacted log lines. Skip the request if either answer would lead to the same decision.

## Decide whether to submit

1. [Choose the arc9 review](../../SPEC.md#choose-the-arc9-review) within the approved call budget. Provide the proposed deliverable, exact draft, relevant context and evidence. Ask whether the claim is ready for its intended audience. Resolve blocking findings and recheck affected evidence.
2. Show what changed, how it was verified and what remains uncertain. The contributor must understand and be able to explain the submission. An arc9 verdict cannot replace that judgment or a required personal review.
3. Recheck the upstream revision, competing work, policy and continued demand. Passing tests and a favorable review alone cannot establish demand.
4. Apply the [delivery safeguards](../../SPEC.md#approve-and-verify-delivery) to the exact issue reply or PR and its destination. For a PR, include the changes and commit message in the approval. Leave DCO sign-off and CLA acceptance to the contributor. If a CLA check appears after submission, provide the project's signing link and verify the result.

## Follow through

For an issue reply, record the evidence, verified link, outstanding question and who can answer it. Delivery can be complete while feedback is pending. If implementation depends on that feedback, wait for it. Recheck the discussion, current revision, demand and competing work before the contributor decides whether to start a PR. Approval to reply grants no permission to claim or implement the issue.

Track test authorization, check results, requested revisions, review approval and merge separately. Say who needs to act next. For a requested revision, explain the feedback, verify the change and obtain approval before pushing or replying.

For staged work, record the submitted PR, the remaining criteria and the decision awaiting maintainer feedback. Wait for that feedback before proposing the next stage. Recheck demand and competing work with the contributor before deciding whether to continue.

Never claim issues automatically, submit in bulk or use submission counts, merge rates or quota consumption as targets. Before expanding this mode, evaluate whether contributors can handle requested changes and follow-up questions through resolution.
