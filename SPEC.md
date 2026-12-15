# Quota Karma · Product specification

**Quota Karma v0.1.0 · Updated December 16, 2026**

Quota Karma helps an external contributor use spare AI capacity to review one open-source pull request (PR) with Codex. The contributor should be able to start from a repository link, ask for a useful review in their own language and decide what, if anything, to send. The scarce resource is the maintainer's attention.

**Release condition.** Functional acceptance and five real PR reviews with the shared core are both required. The maintainer accepted the five reviews completed on December 14, 2026. The trial does not need to be repeated after functional acceptance.

| Decision | Where to look |
| --- | --- |
| Who can review what | [Scope](#scope) and [selection rules](#picking-a-pr) |
| Who controls cost, reviews and posting | [Single-PR authorization](#one-review-one-authorization), [responsibilities](#review-responsibilities) and [publication](#publication-and-follow-up) |
| Installation, private data, updates and recovery | [Architecture and setup](docs/architecture.md) |
| Contributions to this repository | [Contribution policy](CONTRIBUTING.md) |
| Historical results and reporting rules | [Statistics](docs/statistics.md) |
| Required checks and five-review trial | [Release checklist](docs/release.md) |
| Plans beyond v0.1.0 | [Review attribution](#review-attribution-planned) and [Contribution Mode](#contribution-mode-planned) |

## Scope

The first release serves **external reviewers**. It supports finding a PR, reviewing a supplied PR, verifying individual findings, preparing a comment, posting only after approval, following up and closing the review. It can assess an existing bug for a separate issue only when the PR review uncovered it.

| Situation | Required outcome |
| --- | --- |
| No worthwhile finding | Record the reason privately and finish without posting. |
| A concrete issue belongs to the PR | Verify and record it independently of any public draft. Check for duplication, assess its value and draft only when permitted and useful. |
| The reviewer already posted | Verify the actual account, message and PR link. Record it once, associate the findings it covers and respect the reviewer’s follow-up decision. |
| A pre-existing issue falls outside the PR's promise | Evaluate it separately against the current default branch. Keep the PR author out of that decision. |
| A possible security issue arises | Stop the public path for that finding and point the user to the project's official private reporting instructions. If no channel is known, say so and stop. |

No maintainer mode, batch review, unattended posting, independent default-branch bug hunting, private security case management, automated security reporting, fix PRs, issue claiming, translation campaigns or feature proposals in v0.1.0. Users may still select PRs that change documentation or tests.

## First use

A user gives Codex the repository URL and asks it to set up Quota Karma. The release README supplies the actual URL in a prompt like this one.

> Read the README at [repository URL] and help me set up Quota Karma. Check what I already have, ask before installing anything and show me where to open my private workspace.

Codex guides installation and helps with sign-in. A local check confirms readiness without spending an arc9 call or posting anything.

The user then opens the **private workspace** in Codex. No script names, configuration syntax or terminal commands should be required for routine operation.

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

For discovery, prioritize the user's interests, unmet review need, clear behavior, feasibility in the current environment, then variety across projects and authors. Users can set languages, domains, inclusions, exclusions, stars, project size, change type, tooling, candidate count and ordering. Comparing candidates never authorizes reviewing several PRs.

Ship a general strategy and an **opt-in high-leverage example**. The example compares up to three eligible candidates by external reach, shared or cross-component impact and maintainer responsiveness, using stars only to break a remaining tie. Review one at a time. Keep historical personal exclusions and project-policy notes private. Neither strategy uses P1/P2 labels or a risk matrix.

## One review, one authorization

**arc9 is required.** It owns model choice, reasoning effort, service tier and independent review execution. Read the effective settings from arc9. Do not maintain a second model configuration or silently substitute a model.

Before starting, show the selected PR and scope, effective arc9 settings, expected number of arc9 calls, proposed maximum and known significant local costs. Wait for the user's explicit go-ahead for this PR. The user may approve several calls within that review. Stop after this PR. Do not use additional paid APIs by default.

The tool must enforce the approved ceiling across retries and restarts. If the model, effort, tier, authorized scope or required budget changes materially, ask again before proceeding. If a call's outcome is uncertain, account for the attempt before retrying. Never imply the call limit caps total Codex tokens, wall time or subscription spend. Do not guess remaining quota percentages.

## Review responsibilities

| Owner | Decides or enforces |
| --- | --- |
| Program | Pin versions, collect existing discussion, check case identity, isolate execution, rerun tests, compare outputs, check required evidence, enforce approvals and persist state. |
| Language model | Interpret contracts, judge real usage, compare prior discussion, attribute defects, assess actual costs and filter out findings unlikely to help. |
| Human | Approve review scope and cost, weigh the evidence and community context, accept responsibility and approve or decline each exact outgoing message. |

Before asking for approval to post, explain the claim, its evidence and its limits in the reviewer's language. The reviewer must be able to explain what they send and answer questions about it. If something is unclear, offer a concrete example or invite the reviewer to restate it. Correct misunderstandings before proceeding. No quiz is required.

Keep semantic judgment with the model. Do not recreate the removed matrix through severity fields, a fixed taxonomy, predeclared acceptance lists or a second model acting as an arbiter.

### Independent review and verification

1. Check the private case record, PR description, current discussion, related changes and linked issues. Resume prior work where appropriate. Recheck eligibility when starting.
2. Pin the base and head revisions. Send arc9 the change, relevant unchanged context and tests. Keep others' opinions, later fixes and proposed conclusions out of its independent input. Preserve all changes across review slices. If a slice is too large, replan within the approved budget. Do not silently truncate.
3. Recheck discussion and related fixes for each finding. Set aside duplicates and resolved claims individually. Keep working on independent findings.
4. Establish the expected behavior from the contract or independently checkable evidence. Verify the actual result and how supported use produces the **complete** trigger. Compare the same input against the baseline when needed. A difference alone does not identify which result is correct.
5. Decide whether the PR introduced the problem or explicitly promised to fix it. A baseline failure can still fall within that promise. Merely passing through changed code does not establish responsibility.
6. Look for evidence that would disprove or narrow the claim. Explain what users actually experience. Prefer the least expensive check that can change the decision. Keep unresolved claims private.

Check whether the test itself could explain a surprising result. For example, evenly spaced request IDs can all land in the same sampling bucket. Vary the IDs across buckets and compare with a known setting before claiming that a sampling rate is wrong.

### Filtering for usefulness

A reproducible discrepancy can still waste the author's time. Ask what concrete decision the evidence would help the author make before merge. Leave out speculative consequences, minor distractions and feedback already covered. Record why a finding stopped.

A hundred successful reproductions show repeatability under those test conditions. They say nothing about frequency in normal use. A popular API does not establish that callers use a particular combination of options. A wrong query result does not establish lasting data damage. State unverified consequences as unknown and narrow the claim when evidence changes.

## Publication and follow-up

- **PR comment.** Prepare one actionable claim at a time. Include the affected revision, a copyable minimal example, expected and actual results and the observed cost. Use the target project's language and AI rules. Rerun the pinned example and verify the reported outputs before presenting the final text for approval.
- **Related issue.** Consider a separate report only for a pre-existing bug uncovered during the PR review. Check the official reporting route, templates, existing issues and fixes. If already covered, record the link and stop. Otherwise reproduce through a supported entry point on a pinned current default-branch revision. If the issue remains relevant, prepare a separate draft with environment, commands, expected behavior, actual result and impact. Require its own approval and recheck. Link it privately to the originating PR without adding another PR to the statistics.
- **Approval.** Preparing a draft or authorizing a review never grants permission to post. Bind approval to the exact text, destination, finding, evidence, revision and relevant discussion. Before sending, refresh the target and recheck changes. Stop on a duplicate or fix. Reassess changed context and obtain fresh approval for a changed draft or invalidated approval.
- **Delivery.** Record the attempt before sending. Verify the posted text, account and link. If the response is lost, record an unknown outcome and reconcile before any retry. Never post again just because the first request timed out.
- **Follow-up.** Record who acts next. Keep tracking while waiting for a project decision or while the reviewer owes evidence. Record responses, author action and verified fixes separately. Prepare a correction for human approval if new evidence makes prior feedback misleading. Archive the case once the feedback is resolved and no follow-up remains, even if the PR is still open. Track merge status separately.

## Public presentation

Use the name **Quota Karma**, repository name `quota-karma` and tagline **Turn leftover tokens into good karma.** Use the approved [bridge-repair banner](assets/banner.png) and [flowering Q logo](assets/logo.png). Preserve the creator's public identity and link to [selected real reviews](https://shihchengwei-lab.github.io/portfolio/#cases). Use synthetic fixtures for tests only. Do not publish invented reviews as portfolio examples.

Publish one English README. Write shared instructions, documentation, templates, code comments and tests in English. Use the user's language for conversation and private reports. Apply the [MIT License](LICENSE) to the project's original materials and check third-party terms separately.

The release README opens with the banner and the cost of maintainer attention. Invite readers to use spare quota for verification. Make clear that leaving quota unused and completing a review without commenting are both valid choices. Include a dated historical summary. Follow with **Quick Start**, **What Can I Ask?**, **How It Works**, **Responsible Reviewing**, **Real-World Results**, **Requirements & Costs**, **Make It Yours**, **Powered by arc9** and **License**. Keep the approved closing line about code and comments in the [README](README.md).

Include a copyable Codex setup request, a short review-flow diagram, natural-language examples and an explicit warning about AI exaggerating impact. Link to setup and troubleshooting, selection strategies, statistics, architecture and contribution guidance. Explain the role of [arc9](https://github.com/shihchengwei-lab/arc-9) as an independent required dependency.

Keep detailed operational instructions in the core workflow documents. Reflect the [contribution policy](CONTRIBUTING.md) in the repository's agent instructions and GitHub issue and PR templates. Publish a verified private reporting route in `SECURITY.md`. Never advertise an unverified installation path, contact or platform.

## Review attribution (planned)

**Future reporting only.** This proposal adds no behavior, storage changes or release requirements to v0.1.0. The [historical statistics](docs/statistics.md) measure technical confirmation and author action under their original definitions. Neither measure establishes that a reviewer influenced a change.

### Count the response to a review

Use all distinct primary PRs with verified public feedback as the denominator, including unanswered comments. Count each PR once, even if it has several findings, replies or linked fixes. A follow-up PR or issue can supply evidence without adding another review.

Show **direct adoption or confirmation** and **inferred adoption** as separate counts with the same denominator. Break the direct count into adoption and confirmation. Never combine inferred cases into the direct count or describe either count as bugs fixed, merges or proof of causation.

| Classification | Evidence required |
| --- | --- |
| A · Direct adoption | An author or maintainer explicitly takes up the feedback in code, tests, documentation or a linked work item. A project member citing the review and carrying it into a fix also qualifies. |
| B · Direct confirmation | An author or maintainer explicitly confirms the reported behavior or limitation, even if it predates the PR, is intentional or falls outside the PR's scope. A promise to investigate, a thank-you or a scope objection alone is insufficient. |
| Inferred adoption | A later fix or test matches the specific case, nobody explicitly ties the change to the review, and the prior-report check below finds no earlier equivalent report or solution. |
| C · Independent evidence | Another contributor establishes the same problem independently, or an earlier report or fix already covers it. A link to the original PR alone does not credit the review. |
| D · Reviewer verification only | The reviewer's own reproduction establishes the observation within the tested conditions. There is no qualifying external confirmation or adoption. |
| Unclassified | The evidence supports none of the above. Keep untested hypotheses, unanswered test suggestions and refuted premises out of D. |

Apply the first supported row in table order. Tie the classification to the specific finding that qualifies. A direct response to one finding does not validate the others. Keep technical validity, responsibility for the problem, verified fixes, follow-up and merge status separate. For example, an author who adapts the reviewer's test and rules out a suspected leak has adopted the test. Record the negative result alongside that adoption.

### Check attribution before publishing a count

- Start with the original comment and reviewed revision. Check replies, inline reviews, related issues and other PRs, including work that predates the comment or appeared after closure. Match the trigger, observed result and change. Editing the same file or removing a disputed path during a rewrite is insufficient.
- Before inferring adoption, compare the earliest available report and change against the comment. A later rebase can obscure an earlier fix. If the order or match is unclear, leave the inference uncounted. If another person or bot reports the same case after the reviewer but before the fix, disclose the competing report beside the inference.
- Keep the source links, dates, search scope, relevant revision and decision rationale in the private workspace. Reassess the affected PR when new evidence appears. Recalculate dated aggregates from those decisions without overwriting earlier snapshots or reopening resolved discussions merely to seek credit.

## Contribution Mode (planned)

**Next phase only.** This proposal would let a contributor start from a maintainer's request for help and prepare one PR. It adds no commands, permissions or release requirements to v0.1.0. The five accepted PR reviews remain the release trial for review work.

### Choose work the project wants

Start with a concrete, maintainer-backed request. By default, leave `good first issue` tasks for newcomers, even when they also carry `help wanted`. Contributors looking for a first issue can opt in.

Apply the same activity and policy checks used for review. Read the issue discussion, linked decisions and recent changes on the default branch. Check for informal claims, open PRs, shipped fixes and plans to retire the affected feature. If only part of a request remains, assess that part on its own.

Before recommending work, answer three questions in plain language:

1. **Who still needs this?** Cite dated evidence specific to the request. For an older issue, look for fresh evidence such as a renewed request from a maintainer, recurring user reports or a current project rule that the affected example still violates. An open issue, a `help wanted` label, a TODO or activity elsewhere in the project is insufficient on its own.
2. **What would improve?** Describe a concrete problem and how to verify the improvement. Examples include a documented command that fails on a supported version, a recurring test failure or a test that misses a known regression.
3. **Is it worth the maintainer's time?** Weigh the expected benefit against the work of reviewing, verifying and maintaining the change. Prefer a focused change with a clear acceptance check. Skip work that requires reopening a design decision or expanding guidance for a retiring feature unless there is a current need for it.

For example, an old request to replace copied examples may still be worthwhile if today's guide calls for tested examples and the published snippet has drifted. A working example for a feature being phased out offers little benefit without evidence that users still need it.

If the evidence is weak, skip the candidate without asking maintainers to justify its priority. If nothing qualifies, stop or offer to return to PR review. Switching tasks requires a new decision.

Before recommending an issue, check the entire proposed workflow against the project's rules and the contributor's abilities. Include public claims, research, implementation, tests, documentation, commit messages, PR descriptions, disclosure, signatures and replies. A contributor who can verify a guide may still be unable to perform a required personal code review. Skip work that depends on an obligation the contributor cannot meet.

### Choose what one PR should deliver

Map the issue's acceptance criteria to the proposed PR. Split the work only when maintainers can verify and merge each part independently and users benefit even if no follow-up ships. Keep changes together when they must land together to preserve correct behavior. Include the tests for each change in the same PR.

For a partial contribution, state which criteria it meets and what remains open. Link the issue without closing it. For example, speeding up a version query can stand alone if switching versions still works unchanged.

### Prepare and verify one contribution

| Work | Evidence to bring to the contributor |
| --- | --- |
| Improve tests | Show which behavior the test protects, what unnecessary dependency or coverage gap it removes and which assertions still hold. |
| Fix a bug | Reproduce it on a pinned baseline, explain the cause and run the same case plus regression checks against the change. |
| Improve performance | Estimate how much work can be avoided. Compare the same workloads on a pinned baseline and the proposed change, verify equivalent results and report slowdowns alongside gains. |
| Improve technical documentation | Verify the instructions or example against the relevant version. Check the rendered page and links. Separate local observations from untested environments. |

For performance work, measure a typical workload, one that should benefit and a control with no work to eliminate. For example, if a query loads plugins twice, count duplicate loads and time the whole query with some, all and none of the plugins affected. Record the environment, repetitions and absolute timings. Distinguish the estimated savings from the measured improvement.

When changing shared logic, identify other callers and check the behavior they rely on. A diagnostic command may need fresh plugin instances even when reusing them produces identical output. Verify that behavior directly. Choose an arc9 review perspective suited to the main risk, such as cost analysis and measurement for performance changes.

1. Explain the problem, proposed change, limits and cost in plain language. Wait for the contributor to choose the work. If the project asks for a claim, obtain approval for the exact message and verify it was posted before starting.
2. Make the agreed change and verify it in isolation. Give arc9 the proposed change, relevant context, evidence and PR draft for independent review within the approved call budget. Resolve blocking findings and recheck affected evidence before presenting the result.
3. Show the contributor what changed, how it was verified and what remains uncertain. The contributor must understand and be able to explain what they submit, including the evidence and limitations. An arc9 verdict cannot replace that judgment or a required human review.
4. Recheck the upstream revision, competing work and policy before submission. If the investigation changes the scope or reveals a different problem, reassess the need and maintenance cost before proceeding. A passing test or favorable arc9 review alone cannot establish demand. Obtain explicit approval for the exact changes, commit message, PR text and destination. Apply the same approval and delivery safeguards as for review comments. Leave DCO sign-off and CLA acceptance to the contributor. If a CLA check appears after submission, provide the project's signing link and verify the result.

### Follow through

Track test authorization, check results, requested revisions, review approval and merge separately. Say who needs to act next. For a requested revision, explain the feedback, verify the change and obtain approval before pushing or replying. Keep authored PRs separate from review statistics.

For staged work, record the submitted PR, the remaining criteria and the decision awaiting maintainer feedback. Wait for that feedback before proposing the next stage. Recheck demand and competing work with the contributor before deciding whether to continue.

Never claim issues automatically, submit in bulk or use submission counts, merge rates or quota consumption as targets. Before expanding this mode, evaluate whether contributors can handle requested changes and follow-up questions through resolution.
