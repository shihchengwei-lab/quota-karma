# Quota Karma · Product specification

**Quota Karma v0.1.0 · Updated December 17, 2026**

**Mission.** Use spare AI capacity to create verifiable value for open source, within the contributor's ability to take responsibility and with respect for maintainers' time.

**Current release.** Quota Karma helps an external contributor review **one open-source pull request (PR) at a time** with Codex and arc9. The reviewer chooses what to check, how much to spend and whether to speak. A review that ends without a comment is a complete outcome.

Use the [product principles](#product-principles) to reason about tradeoffs and the [maintenance rules](#maintaining-this-specification) to decide when this specification needs to change.

| Decision | v0.1.0 requirements |
| --- | --- |
| What can I ask Codex to do? | [Scope](#scope) · [First use](#first-use) |
| Which PRs qualify? | [Fixed rules and preferences](#picking-a-pr) |
| What needs my approval? | [Review scope and cost](#one-review-one-authorization) · [Each outgoing message](#publication-and-follow-up) |
| What makes feedback worth sending? | [Responsibilities and verification](#review-responsibilities) |
| Where do my records live? | [Private workspaces, updates and recovery](docs/architecture.md) |
| What does this release promise? | [Public presentation](#public-presentation) · [Historical statistics](docs/statistics.md) · [Release checks](docs/release.md) |
| How do I contribute to Quota Karma itself? | [Contribution policy](CONTRIBUTING.md) |

**Planned only.** [Review attribution](#review-attribution-planned) describes how to report responses to feedback. [Contribution Mode](#contribution-mode-planned) covers sharing evidence or proposing a change in response to an issue. Neither proposal adds commands, permissions or acceptance requirements to v0.1.0.

## Product principles

These principles guide both review and future contribution work. The release rules below define what the tool can do today.

1. **Respect maintainers' time.** Weigh the benefit to users against the effort to review, verify, integrate and maintain the result. Ask [what decision the evidence would change](#filtering-for-usefulness). When the answer is unclear, stopping without a public message is a valid outcome.
2. **Limit claims to the evidence.** State what was observed, under which conditions, and what could overturn the conclusion. A [reproducible result](#independent-review-and-verification) establishes behavior under those conditions. Frequency, impact and responsibility each need their own evidence.
3. **Give decisions to the people who bear responsibility.** The project sets participation rules. The contributor chooses work they can explain, verify and follow through on. [Tools enforce limits and models assess evidence](#review-responsibilities). Neither can fulfill an obligation the project assigns to a person.
4. **Choose the smallest contribution that stands on its own.** A contribution is complete when it gives maintainers enough evidence to make the next decision. A reproducible example may settle which path to investigate while the issue stays open. If code is needed, keep the change and its tests together. [Split work](#choose-what-one-pr-should-deliver) only when each part can be verified independently and still helps if work stops there.
5. **Keep independent facts separate.** A maintainer can adopt a test that rules out a suspected defect. An independent fix can corroborate a finding without establishing that the review prompted it. Preserve both conclusions in [follow-up](#close-the-review) and [attribution](#review-attribution-planned).
6. **Make external actions traceable.** Tie each [authorized review](#one-review-one-authorization) and [outgoing message](#approve-and-verify-delivery) to its scope, evidence, approval and observed outcome. Use the [private case record](docs/architecture.md#state-and-execution) to resume work and resolve uncertainty before repeating an action.

### Choose the arc9 review

Focus the primary review on the risk most likely to overturn the decision. For a performance claim, check the cost of the complete operation. For a deletion rule, check what the system can still know after a restart.

Consider an independent second perspective only for a distinct unresolved question that could change the decision and that the same evidence can answer. For example, can any caller still request deletion when the result is unknown? Verify that both reviews use the same fixed materials and common review rules. Withhold the first verdict. If a field observation is missing, seek that evidence instead.

This guidance concerns review judgment. It does not authorize extra calls, change the [call ceiling](#one-review-one-authorization) or replace required coverage of separate review slices.

### When evidence changes

Revisit the decisions that depend on the changed fact. Preserve valid evidence with its original revision and date. Keep all required checks before publishing.

| New information | What to reassess |
| --- | --- |
| The PR changes after a reproduction | Check the affected behavior on the new revision and reconsider the draft and its approval. The earlier result still describes the earlier revision. |
| The project changes its AI policy | Recheck each remaining activity, including replies, against the new rules before proceeding. |
| Another contributor takes the issue or the feature is being retired | Recheck whether any [requested work](#choose-work-the-project-wants) still has independent value. |
| An earlier equivalent fix surfaces after a review | Revisit [inferred adoption](#check-attribution-before-publishing-a-count). Keep the original technical observation and dated snapshots intact. |

## Scope

Start with a repository, a specific PR or a request to find one. Follow the [review workflow](WORKFLOW.md) through verification, optional publication and follow-up. A separate issue is in scope only for a pre-existing problem uncovered during that review.

| Situation | Required outcome |
| --- | --- |
| No worthwhile finding | Record the reason privately and finish without posting. |
| A concrete issue belongs to the PR | Verify and record it independently of any public draft. Check for duplication, assess its value and draft only when permitted and useful. |
| The reviewer already posted | Verify the actual account, message and PR link. Record it once, associate the findings it covers and respect the reviewer’s follow-up decision. |
| A pre-existing issue falls outside the PR's promise | Evaluate it separately against the current default branch. Keep the PR author out of that decision. |
| A possible security issue arises | Stop the public path for that finding and point the user to the project's official private reporting instructions. If no channel is known, say so and stop. |

No maintainer mode, batch review, unattended posting, independent default-branch bug hunting, private security case management, automated security reporting, fix PRs, issue claiming, translation campaigns or feature proposals in v0.1.0. Users may still select PRs that change documentation or tests.

## First use

The [README](README.md#quick-start) provides a setup request with the repository URL. Codex checks prerequisites, asks before installing software, helps with sign-in and shows the user where to open the private workspace. The local readiness check spends no arc9 calls and posts nothing.

In that workspace, routine requests should work in the user's language without script names, configuration syntax or terminal commands.

| The user asks | Quota Karma does |
| --- | --- |
| “Find me an open-source PR worth reviewing.” | Apply the default strategy, explain the first suitable candidate and wait for approval. |
| “I use this project every day. Can I help review a PR with AI?” | Use the supplied project link. Check the rules for private AI-assisted review and public comments separately before suggesting a PR. |
| “Review this PR.” | Apply the direct-PR rules below. Present the proposed scope and cost before starting. |
| “Has anyone responded to my reviews?” | Recheck the relevant discussions and changes. Update who needs to act next. |

## Picking a PR

**A behavior worth verifying is enough.** The reviewer need not suspect a bug, predict severity or prove widespread impact before selection. Describe the project, the change, the behavior to verify and likely environment costs. When nothing qualifies, explain why and stop.

### Rules no strategy can override

- Review open, non-draft PRs only. Reject merged or closed PRs, including directly supplied ones.
- Require a GitHub author association of `CONTRIBUTOR`, `COLLABORATOR`, `MEMBER` or `OWNER`. Skip first-timer, first-time contributor, unaffiliated and unknown associations. This is a selection rule. Always isolate execution regardless of author.
- Read the target's current contribution and AI rules, review guidance, relevant templates, PR-specific instructions and official security reporting policy. Check private analysis, drafting a public comment, posting it and replying to reviewers separately. If a project requires personal authorship, editing or verification, confirm the reviewer can meet that requirement before recommending the activity. Approval alone cannot fulfill it. Record sources privately. If rules cannot be checked, defer. If checked and silent, record that. Skip prohibited or incompatible activity.
- Check existing work, isolate third-party execution, stop public handling of security concerns and require explicit human approval of each final message. No preference can waive these obligations.

### Defaults and overrides

Use the following defaults unless the user supplies a preference in plain language. A direct request changes discovery only. Review quality and publication requirements stay the same.

| Choice | Automatic selection | Direct PR |
| --- | --- | --- |
| Age since creation | 8 hours through 7 days, inclusive | Ignore age |
| Existing substantive review by another person | Skip. Bot checks and the author's own review do not count. | Allow a second opinion. Still check each finding for duplicates. |
| Waiting for project replies | Pause at 3 distinct PRs awaiting an author or maintainer in the same repository. Work waiting on us does not count. | Warn at the limit |
| Author diversity | Prefer someone not reviewed recently | Ignore |
| Project activity and reach | Favor repositories where maintainers recently reviewed or merged outside contributions. No minimum adoption, star count or external-use evidence. | Ignore ranking |
| Candidate count | Stop at the first suitable PR | Use the supplied PR |
| Scope | Favor a behavior change that can be checked | Use the requested focus |

Judge activity in the target repository. Look for a recent human response to a comparable external PR and check whether similar submissions sit unanswered. A busy parent organization, automated updates or a high star count alone tell us little about who will read the review. Respect project limits on posting frequency and avoid sending several messages about the same problem.

For discovery, prioritize the user's interests, unmet review need, clear behavior, feasibility in the current environment, then variety across projects and authors. Users can set languages, domains, inclusions, exclusions, stars, project size, change type, tooling, candidate count and ordering.

Ship a general strategy and an **opt-in high-leverage example**. The example compares up to three eligible candidates by external reach, shared or cross-component impact and maintainer responsiveness, using stars only to break a remaining tie. Review one at a time. Keep historical personal exclusions and project-policy notes private. Neither strategy uses P1/P2 labels or a risk matrix.

## One review, one authorization

**arc9 is required.** It selects the model, reasoning effort and service tier and runs the independent review. Read its [effective settings](scripts/README.md#arc9-handoff) directly. Never maintain a second configuration or silently substitute a model.

| When | Required decision |
| --- | --- |
| Before starting | Show the PR, scope, effective settings, estimated and maximum arc9 calls, and significant local costs. Wait for explicit approval for this PR. One approval may cover several calls. |
| During review | Enforce the ceiling across retries and restarts. Count an uncertain attempt before retrying. Pause for renewed approval if the model, effort, tier, scope or required budget changes materially. |
| Before posting | Obtain [separate approval](#publication-and-follow-up) for the exact message and destination. |
| After this PR | Stop. Choosing a strategy or comparing candidates never authorizes another review. |

The call ceiling covers arc9 attempts only. It cannot cap total Codex tokens, elapsed time or subscription spending. Do not estimate remaining quota percentages or use additional paid APIs by default.

## Review responsibilities

| Owner | Decides or enforces |
| --- | --- |
| Program | Pin versions, collect existing discussion, check case identity, isolate execution, rerun tests, compare outputs, check required evidence, enforce approvals and persist state. |
| Language model | Interpret contracts, judge real usage, compare prior discussion, attribute defects, assess actual costs and filter out findings unlikely to help. |
| Human | Approve review scope and cost, weigh the evidence and community context, accept responsibility and approve or decline each exact outgoing message. |

Keep semantic judgment with the model. Do not recreate the removed matrix through severity fields, a fixed taxonomy, predeclared acceptance lists or a second model acting as an arbiter.

### Independent review and verification

1. Check the private case record, PR description, current discussion, related changes and linked issues. Resume prior work where appropriate. Recheck eligibility when starting.
2. Pin the base and head revisions. [Choose the review focus](#choose-the-arc9-review) and send arc9 the change, relevant unchanged context and tests. Keep others' opinions, later fixes and proposed conclusions out of its independent input. Preserve all changes across review slices. If a slice is too large, replan within the approved budget. Do not silently truncate.
3. Recheck discussion and related fixes for each finding. Set aside duplicates and resolved claims individually. Keep working on independent findings.
4. Establish the expected behavior from the contract or independently checkable evidence. Verify the actual result and how supported use produces the **complete** trigger. Compare the same input against the baseline when needed. A difference alone does not identify which result is correct.
5. Decide whether the PR introduced the problem or explicitly promised to fix it. A baseline failure can still fall within that promise. Merely passing through changed code does not establish responsibility.
6. Look for evidence that would disprove or narrow the claim. Explain what users actually experience. Prefer the least expensive check that can change the decision. Keep unresolved claims private.

Check whether the test itself could explain a surprising result. For example, evenly spaced request IDs can all land in the same sampling bucket. Vary the IDs across buckets and compare with a known setting before claiming that a sampling rate is wrong.

### Filtering for usefulness

A reproducible discrepancy can still waste the author's time. Ask what concrete decision the evidence would help the author make before merge. Leave out speculative consequences, minor distractions and feedback already covered. Record why a finding stopped.

A hundred successful reproductions show repeatability under those test conditions. They say nothing about frequency in normal use. A popular API does not establish that callers use a particular combination of options. A wrong query result does not establish lasting data damage. State unverified consequences as unknown and narrow the claim when evidence changes.

## Publication and follow-up

### Decide what to send

| Destination | Evidence and limits |
| --- | --- |
| PR discussion | Draft one actionable claim at a time in the project's language and follow its AI rules. Include the revision, a copyable minimal example, expected and actual results and the observed cost. Rerun the pinned example and verify the outputs before requesting approval. |
| [Separate issue](WORKFLOW-issue.md) | Verify a pre-existing problem on a supported entry point at a pinned current default-branch revision. Check the official reporting route, templates, existing issues and fixes. If already covered, record the link and stop. Otherwise include the environment, commands, expected and actual results and impact. Link the issue privately to the originating review without counting a second PR. |

### Approve and verify delivery

1. Explain the claim, evidence and limits in the reviewer's language. The reviewer must be able to explain the message and answer questions. Use an example or invite a restatement to clear up misunderstandings. No quiz is required.
2. Obtain explicit approval for each exact message and destination, tied to the finding, evidence, revision and relevant discussion. A separate issue needs its own approval.
3. Refresh the target, discussion and related fixes before sending. Stop on a duplicate or resolved claim. Reassess changed context and renew approval if the text changes or the original approval no longer applies.
4. Record the attempt. Verify the account, posted text and permanent link. If the response is lost, mark delivery unknown and reconcile before considering a retry. A timeout alone never justifies reposting.

### Close the review

Record who acts next. Keep tracking while a project decision or evidence from the reviewer is outstanding. If new evidence makes a public claim misleading, prepare a correction for human approval. Archive once the feedback is resolved and no follow-up remains, even if the PR stays open.

Use the private case registry to derive follow-up lists. Track technical confirmation, PR responsibility, author action, verified fixes and merge status separately. Preserve evidence needed by open questions.

## Public presentation

### Release acceptance

Both [functional checks](docs/release.md#functional-acceptance) and five real PR reviews with the shared core are required. The maintainer accepted the five reviews completed on December 14, 2026. Functional acceptance does not require repeating the trial.

### Release materials

Use the name **Quota Karma**, repository name `quota-karma` and tagline **Turn leftover tokens into good karma.** Use the approved [bridge-repair banner](assets/banner.png) and [flowering Q logo](assets/logo.png). Preserve the creator's public identity and link to [selected real reviews](https://shihchengwei-lab.github.io/portfolio/#cases). Use synthetic fixtures for tests only. Do not publish invented reviews as portfolio examples.

Publish one English README. Write shared instructions, documentation, templates, code comments and tests in English. Use the user's language for conversation and private reports. Apply the [MIT License](LICENSE) to the project's original materials and check third-party terms separately.

The release README opens with the banner and the cost of maintainer attention. Invite readers to use spare quota for verification. Make clear that leaving quota unused and completing a review without commenting are both valid choices. Include a dated historical summary. Follow with **Quick Start**, **What Can I Ask?**, **How It Works**, **Responsible Reviewing**, **Real-World Results**, **Requirements & Costs**, **Make It Yours**, **Powered by arc9** and **License**. Keep the approved closing line about code and comments in the [README](README.md).

Include a copyable Codex setup request, a short review-flow diagram, natural-language examples and an explicit warning about AI exaggerating impact. Link to setup and troubleshooting, selection strategies, statistics, architecture and contribution guidance. Explain the role of [arc9](https://github.com/shihchengwei-lab/arc-9) as an independent required dependency.

Keep detailed operational instructions in the core workflow documents. Reflect the [contribution policy](CONTRIBUTING.md) in the repository's agent instructions and GitHub issue and PR templates. Publish a verified private reporting route in `SECURITY.md`. Never advertise an unverified installation path, contact or platform.

## Review attribution (planned)

### Count the response to a review

Use all distinct primary PRs with verified public feedback as the denominator. Include unanswered comments. Count each PR once, even when it has several findings or linked fixes. Use follow-up issues and PRs as evidence only.

Report two figures side by side, each over that same denominator.

- **Direct confirmation or action** combines direct adoption (A) and direct confirmation (B). Show the breakdown.
- **Inferred adoption** covers matching changes without an explicit link to the review. Keep it separate even when a fix appears to match exactly.

Neither figure measures bugs fixed, merges or causation. Keep the [historical statistics](docs/statistics.md) under their original definitions.

### Classify each PR once

Use the first supported row. Only A and B count toward the direct figure. Record the finding that qualifies and what the evidence establishes. A response to one finding does not validate the others.

| Classification | Evidence required |
| --- | --- |
| A · Direct adoption | An author or maintainer explicitly takes up the feedback in code, tests, documentation or a linked work item. A project member citing the review and carrying it into a fix also qualifies. |
| B · Direct confirmation | An author or maintainer explicitly confirms the reported behavior or limitation, even if it predates the PR, is intentional or falls outside the PR's scope. A promise to investigate, a thank-you or a scope objection alone is insufficient. |
| Inferred adoption | A later fix or test matches the specific case, nobody explicitly ties the change to the review, and the prior-report check below finds no earlier equivalent report or solution. |
| C · Independent evidence | Another contributor establishes the same problem independently, or an earlier report or fix already covers it. A link to the original PR alone does not credit the review. |
| D · Reviewer verification only | The reviewer's own reproduction establishes the observation within the tested conditions. There is no qualifying external confirmation or adoption. |
| Unclassified | The evidence supports none of the above. Untested hypotheses, unanswered test suggestions and refuted premises do not count as reviewer verification. |

For the [test that rules out a defect](#product-principles), record A for adoption of the test and record the suspected defect as refuted. For an independent fix with no evidence of uptake or direct confirmation, record C.

### Check attribution before publishing a count

- Start with the original comment and reviewed revision. Check replies, inline reviews, related issues and other PRs, including work that predates the comment or appeared after closure. Match the trigger, observed result and change. Editing the same file or removing a disputed path during a rewrite is insufficient.
- Before inferring adoption, compare the earliest available report and change against the comment. A later rebase can obscure an earlier fix. If the order or match is unclear, leave the inference uncounted. If another person or bot reports the same case after the reviewer but before the fix, disclose the competing report beside the inference.
- Keep the source links, dates, search scope, relevant revision and decision rationale in the private workspace. Reassess the affected PR when new evidence appears. Recalculate dated aggregates from those decisions without overwriting earlier snapshots or reopening resolved discussions merely to seek credit.

## Contribution Mode (planned)

This mode would help a contributor answer one open question in an existing issue or prepare one PR. Record issue contributions, authored PRs and reviews of others' PRs separately. Link related work without counting an issue reply as a PR or a review.

### Choose work the project wants

Start with a concrete, maintainer-backed request. By default, leave `good first issue` tasks for newcomers, even when they also carry `help wanted`. Contributors looking for a first issue can opt in.

Apply the [activity and policy checks](#picking-a-pr) to the target project. Read the issue discussion, linked decisions and recent changes on the default branch. Check for informal claims, open PRs, shipped fixes and plans to retire the affected feature. If only part of a request remains, assess that part on its own.

Before recommending an issue, check the entire proposed workflow against the project's rules and the contributor's abilities. Include public claims, research, implementation, tests, documentation, commit messages, PR descriptions, disclosure, signatures and replies. A contributor who can verify a guide may still be unable to perform a required personal code review. Skip work that depends on an obligation the contributor cannot meet.

Answer three questions in plain language before recommending work.

1. **Who still needs this?** Cite dated evidence specific to the request. For an older issue, look for fresh evidence such as a renewed request from a maintainer, recurring user reports or a current project rule that the affected example still violates. An open issue, a `help wanted` label, a TODO or activity elsewhere in the project is insufficient on its own.
2. **What would improve?** Describe a concrete problem and how to verify the improvement. Examples include a documented command that fails on a supported version, a recurring test failure or a test that misses a known regression.
3. **Is it worth the maintainer's time?** Weigh the expected benefit against the work of reviewing, verifying and maintaining the change. Prefer a focused change with a clear acceptance check. Skip work that requires reopening a design decision or expanding guidance for a retiring feature unless there is a current need for it.

For example, an old request to replace copied examples may still be worthwhile if today's guide calls for tested examples and the published snippet has drifted. A working example for a feature being phased out offers little benefit without evidence that users still need it.

If the evidence is weak, skip the candidate without asking maintainers to justify its priority. If nothing qualifies, stop or offer to return to PR review. Switching tasks requires a new decision.

### Choose what to contribute

Distinguish the reporter's original scenario from the project's wider needs. What does the thread already establish? What decision is still open? What evidence can this contributor add that would change it?

Choose the smallest useful result. A minimal reproduction, independent measurement, diagnosis, comparison of tested options or PR can each stand alone. If someone is implementing a fix, respect their scope. An unmeasured compatibility risk may still warrant an independent test. If the thread already answers the question, stop without posting.

### Choose what one PR should deliver

Map the issue's acceptance criteria to the proposed PR. Split the work only when maintainers can verify and merge each part independently and users benefit even if no follow-up ships. Keep changes together when they must land together to preserve correct behavior. Include the tests for each change in the same PR.

For a partial contribution, state which criteria it meets and what remains open. Link the issue without closing it. For example, speeding up a version query can stand alone if switching versions still works unchanged.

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

For performance work, measure a typical workload, one that should benefit and a control with no work to eliminate. For example, if a query loads plugins twice, count duplicate loads and time the whole query with some, all and none of the plugins affected. Record the environment, repetitions and absolute timings. Distinguish the estimated savings from the measured improvement.

Report component timings separately from the complete user operation. A faster inner loop can leave the reported workload unchanged. Distinguish configured limits from observed counts.

When changing shared logic, identify other callers and check the behavior they rely on. A diagnostic command may need fresh plugin instances even when reusing them produces identical output. Verify that behavior directly.

### Decide what the evidence supports

A reproduction establishes a failure under the tested conditions. A control showing that a propagated error prevents deletion supports a proposed fix. Only rerunning the failure against the actual patch and checking legitimate deletion can establish that the patch fixes that path while preserving cleanup. Merge readiness also depends on compatibility, regression checks and project requirements.

An issue reply can be ready while the incident cause or fix remains open. State what is known, what is uncertain, what observation would distinguish the explanations and how it would change the next step. If only the reporter can check, ask for the smallest useful observation, such as the order of two redacted log lines. Skip the request if either answer would lead to the same decision.

### Decide whether to submit

1. [Choose the arc9 review](#choose-the-arc9-review) within the approved call budget. Provide the proposed deliverable, exact draft, relevant context and evidence. Ask whether the claim is ready for its intended audience. Resolve blocking findings and recheck affected evidence.
2. Show what changed, how it was verified and what remains uncertain. The contributor must understand and be able to explain the submission. An arc9 verdict cannot replace that judgment or a required personal review.
3. Recheck the upstream revision, competing work, policy and continued demand. Passing tests and a favorable review alone cannot establish demand.
4. Apply the [delivery safeguards](#approve-and-verify-delivery) to the exact issue reply or PR and its destination. For a PR, include the changes and commit message in the approval. Leave DCO sign-off and CLA acceptance to the contributor. If a CLA check appears after submission, provide the project's signing link and verify the result.

### Follow through

For an issue reply, record the evidence, verified link, outstanding question and who can answer it. Delivery can be complete while feedback is pending. If implementation depends on that feedback, wait for it. Recheck the discussion, current revision, demand and competing work before the contributor decides whether to start a PR. Approval to reply grants no permission to claim or implement the issue.

Track test authorization, check results, requested revisions, review approval and merge separately. Say who needs to act next. For a requested revision, explain the feedback, verify the change and obtain approval before pushing or replying.

For staged work, record the submitted PR, the remaining criteria and the decision awaiting maintainer feedback. Wait for that feedback before proposing the next stage. Recheck demand and competing work with the contributor before deciding whether to continue.

Never claim issues automatically, submit in bulk or use submission counts, merge rates or quota consumption as targets. Before expanding this mode, evaluate whether contributors can handle requested changes and follow-up questions through resolution.

## Maintaining this specification

**Start with the decision a new case would change.** Apply the existing principles and the relevant workflow first. If they already give a clear answer, record the decision in the private case history. Add a public example only when it clarifies a recurring ambiguity and can be shared safely.

Change a requirement only when the current rules leave a material decision unresolved, conflict with one another or lead to a decision that evidence shows is wrong.

1. **Explain the gap.** Identify the decision, the evidence that exposed it and the principle involved. If the principle itself fails, revise it and check every dependent rule.
2. **Put the rule where it belongs.** Keep shared decisions here, operational steps in the relevant workflow, enforcement details in the [architecture](docs/architecture.md) and adjustable preferences in [strategies](strategies/default.md). Link to the authoritative rule instead of copying it. Keep personal exclusions and case records private.
3. **Check both sides of the boundary.** Describe a case whose outcome should change and a nearby case whose outcome should stay the same. For example, a matching fix that predates a comment rules out inferred adoption. A later test explicitly credited to that comment still counts as direct adoption.
4. **Preserve the release boundary.** Label proposals as planned until implemented and verified. Check affected guidance, links and [release criteria](docs/release.md). Keep published snapshots tied to their original definitions and dates.
