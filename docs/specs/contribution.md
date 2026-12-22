# Contribution Mode

[Proposal status and release scope](../../SPEC.md#contribution-mode-planned) · [Product principles](../../SPEC.md#product-principles)

[Contribution Planning](../../SPEC.md#contribution-planning) has been available since v0.2.0. The full Contribution Mode described here remains planned. Help a contributor answer one open question in an existing issue or prepare one PR. Link related work but record issue replies, authored PRs and reviews of others' PRs separately.

## Decision rules

### Choose work the project wants

Screen for the contributor's goal before investigating. For an issue reply, identify the open question. For a PR, verify that the project accepts changes from this contributor and that a useful change can stand alone. For reviews, use [PR selection](../../SPEC.md#picking-a-pr). Ask before switching tasks or goals.

Start with a concrete, maintainer-backed request. By default, leave `good first issue` tasks for newcomers, even when they also carry `help wanted`. Contributors looking for a first issue can opt in.

Apply the [activity and policy checks](../../SPEC.md#picking-a-pr) to the target project. Read the issue discussion, linked decisions and recent changes on the default branch. Check for informal claims, open PRs, shipped fixes and plans to retire the affected feature. If only part of a request remains, assess that part on its own.

Before recommending work, check the entire proposed workflow against both the project's rules and the contributor's ability to explain, verify and follow through on it. Include public claims, research, implementation, tests, documentation, commit messages, PR descriptions, disclosure, signatures and replies. Skip work requiring personal review or other commitments the contributor cannot fulfill.

Answer three questions in plain language before recommending work.

1. **Who still needs this?** Cite dated evidence specific to the request. Older requests need fresh support. An open issue, label, TODO or activity elsewhere is insufficient.
2. **What would improve?** Identify the affected users and workflows. Explain which decision new evidence could change or which behavior a fix would improve, and how to verify the result. Count any necessary verification this would save maintainers as a benefit.
3. **Why this candidate now?** Organization preferences can narrow the search. Would the benefit [justify the full cost](../../SPEC.md#product-principles) without the project's name? Apply the [workload, capacity and selection rules](../../SPEC.md#defaults-and-overrides). Give the strongest reason, citing [prior feedback](#track-how-others-use-issue-evidence) if it affected the choice, and state any uncertainty about reach.

Skip weak candidates without asking maintainers to justify them. Reopening settled decisions or expanding guidance for retiring features requires current demand. If nothing qualifies, stop or offer PR review.

### Choose what to contribute

Separate the reporter's scenario from the wider project need. Respect work in progress. If the thread already answers the question, stop without posting.

Choose the smallest independently useful result. If a reproduction, measurement, diagnosis or comparison answers the question, stop there unless new evidence warrants moving on to a fix.

### Choose what one PR should deliver

Map acceptance criteria to the PR. Trace each new responsibility to a confirmed need or behavior it must protect. A mechanism's own failure modes cannot justify adding it.

Split work only when maintainers can verify and merge each part independently and users benefit even if no follow-up ships. Keep interdependent changes together to preserve correct behavior. Include tests for each change in the same PR.

For a partial contribution, state which criteria it meets and what remains open. Link the issue without closing it.

### Agree on scope before starting

Explain the problem, intended result, limits and cost in plain language. Wait for the contributor to choose the work. If the project asks for a claim, obtain approval for the exact message and verify delivery before starting. Reassess demand and maintenance cost if investigation reveals a different problem or changes the scope.

### Prepare and verify one contribution

Investigate or prepare the agreed change in isolation. Pin the revisions and record the environment, steps, expected and observed results. Identify what ran directly and what a simulator, injected fault or test double supplied.

| Work | Evidence to bring to the contributor |
| --- | --- |
| Reproduce or diagnose | Identify the trigger and a nearby control. To attribute an incident, match the observed path to evidence from the affected environment. When a related PR exists, distinguish the reported version and current default branch from the PR's base and head. |
| Compare options | Test the original workload and relevant compatibility constraints on the same baseline. Say which options can stand alone, compete or work together. Measure the combination before claiming a combined benefit. |
| Improve tests | Show which behavior the test protects, what unnecessary dependency or coverage gap it removes and which assertions still hold. |
| Fix a bug | Reproduce it on a pinned baseline, explain the cause and run the same case plus regression checks against the change. |
| Improve performance | Estimate how much work can be avoided. Compare the same workloads on a pinned baseline and the proposed change, verify equivalent results and report slowdowns alongside gains. |
| Improve technical documentation | Verify the instructions or example against the relevant version. Check the rendered page and links. Separate local observations from untested environments. |
| Fix a build, package, release or deployment | [Exercise the delivered result](#verify-what-users-receive) through the supported user path. |

For performance work, measure a typical workload, one that should benefit and a control with no work to eliminate. Report repetitions, absolute timings and whether variability could change the decision. Separate component cost from total time, configured limits from observed counts and estimates from measured gains.

Check other callers of shared logic directly, including requirements that visible output cannot establish.

### Decide when to extend an experiment

After reproduction, look for a nearby scenario that could change the fix or reveal a compatibility requirement.

Complete required acceptance and regression checks. Before each optional experiment or follow-up reply, identify which outcomes would change the next action. Stop if none would. If further optimization depends on the project's workload or acceptable cost, seek contributor approval to present the measured tradeoff and await the maintainer's choice.

### Verify what users receive

Install the package or access the deployment as a user would. Run the same operation against the affected release and the proposed replacement. Record which artifacts and environments were exercised. If only a component was tested, state which delivery steps remain unchecked and limit the claim accordingly.

Use one acceptance check wherever platforms promise the same behavior. Document intentional differences and apply the check only where the promise holds. If a proxy is unavoidable, explain which failures it can miss.

### Decide what the evidence supports

A requested check can be a complete contribution even when it finds no defect if the [verification record](#prepare-and-verify-one-contribution) answers the maintainer's question and makes the limits clear.

A control can support a proposed fix. To claim the patch works, rerun the original failure and check behavior that must remain intact against the actual change. Merge readiness also depends on compatibility, regression checks and project requirements.

An issue reply can be ready while the incident cause or fix remains open. State what is known, what is uncertain, what observation would distinguish the explanations and how it would change the next step. If only the reporter can check, ask for the smallest useful observation. Skip the request if either answer would lead to the same decision.

### Decide whether to submit

1. [Choose the arc9 review](../../SPEC.md#choose-the-arc9-review) within the approved call budget. Provide the proposed deliverable, exact draft, relevant context and evidence. Ask whether the approach is justified and the claim is ready for its audience. Resolve blockers and recheck affected evidence before proceeding.
2. Show what changed, how it was verified and what remains uncertain. The contributor must understand and be able to explain the submission. An arc9 verdict cannot replace that judgment or a required personal review.
3. Recheck the upstream revision, competing work, policy and continued demand. Passing tests and a favorable review alone cannot establish demand. Apply the [complexity budget](../../SPEC.md#product-principles) to the benefit the evidence now supports. If it no longer justifies the remaining review, integration and maintenance costs, narrow the change or stop. Ignore effort already spent.
4. Apply the [delivery safeguards](../../SPEC.md#approve-and-verify-delivery) to the exact issue reply or PR and its destination. For a PR, include the changes and commit message in the approval. Leave DCO sign-off and CLA acceptance to the contributor. If a CLA check appears after submission, provide the project's signing link and verify the result.

### Follow through

Record the verified link, evidence, unmet criteria, outstanding decision, who decides and who acts next. An issue reply can be delivered while feedback is pending. Wait if implementation depends on the answer. For a staged PR, record the remaining criteria and the decision awaiting maintainer feedback. Wait for that feedback before proposing the next stage. Recheck the discussion, revision, demand and competing work before the contributor decides whether to proceed. Approval to reply grants no permission to claim or implement an issue. Neither delivery nor archival grants that permission. Apply the [follow-up rules](../../SPEC.md#close-the-review).

Track test authorization, check results, requested revisions, review approval and merge separately. For a requested revision, explain the feedback, verify the change and obtain approval before pushing or replying.

If new evidence or a mistaken assumption undermines the [submission decision](#decide-whether-to-submit), revisit it. If a narrower PR still cannot justify the cost, recommend withdrawal. Obtain approval for closure and any message, verify the outcome and record voluntary withdrawal separately from rejection.

Never claim issues automatically, submit in bulk or use submission counts, merge rates or quota consumption as targets. Before expanding this mode, evaluate whether contributors can handle requested changes and follow-up questions through resolution.

### Track how others use issue evidence

Record each observation separately with a dated link, the person's role and the result they addressed. These can overlap or occur in any order. Keep them separate from PR merges and [PR review attribution](attribution.md).

| Observation | Evidence |
| --- | --- |
| Follow-up requested | Someone returns with a specific question or asks the contributor to verify a change. |
| Method reused | Someone explicitly uses the contributor's procedure to evaluate a change. Record the result separately. |
| Independent reproduction | Someone else reports rerunning the case and gives the matching result. |
| Broader scope confirmed | The reporter or maintainer explains why an additional scenario matters. |
| Acceptance criteria changed | A revised requirement or regression test covers the added scenario. |
| Design influenced | A decision maker explicitly cites the evidence when choosing a tradeoff. |
| Change adopted | The project incorporates the fix, test or documentation. Link the accepted change. |

Require evidence of a connection before attributing a change to the contribution. Record an unlinked match as corroboration and leave its cause unknown.

## Validation cases

| Situation | Expected decision |
| --- | --- |
| An old request concerns a copied example. | Consider it if the published example has drifted from a current requirement for tested examples. Skip a working example for a retiring feature without fresh demand. |
| A fix is already underway. | Leave implementation to its owner. An unanswered compatibility question can still justify an independent test. |
| A query loads plugins twice. | Count duplicate loads and time the full query with some, all and none affected. Preserve fresh instances for diagnostics that require them even if output matches. |
| A missing completion event returns after a fix. | Interleave two tools. Each should receive one complete result after its last update. Preserve separately promised partial events. |
| Propagating an error prevents accidental deletion in a simulation. | Report the control. Check both the error path and legitimate cleanup on the patch before claiming a fix. |
| Accuracy improves at a measured performance cost. | If the acceptable cost depends on the project's target workload, wait for that choice before optimizing further. |
| A reporter explains why a new scenario matters and thanks the contributor. | Record broader scope. Thanks alone establishes no outcome and the reporter's preference cannot establish a maintainer's design decision. |
| A maintainer asks for another measurement using the proposed method. | Record the invitation. Count reuse only when someone uses the method. Neither observation alone confirms the finding or credits a fix. |

### OpenSpiel wheel acceptance

Apply [the delivery rule](#verify-what-users-receive) to Hanabi on Windows, Linux and macOS. From the installed wheel, check registration of `hanabi`, load a two-player game, deal the initial hand, compare the observation length with the size declared by the game and play a legal turn.

Fail if Hanabi is missing or any step fails, even if the total game count is unchanged. Pass when those steps succeed despite differences in unrelated games. The length comparison checks internal consistency only. It cannot detect a shared error in both values.
