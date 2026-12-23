# Quota Karma · Product specification

**Quota Karma v0.2.1 · Updated December 23, 2026**

**Mission.** Use spare AI capacity to create verifiable value for open source, within the contributor's ability to take responsibility and with respect for maintainers' time.

**Current release.** Quota Karma helps an external contributor [plan the next contribution](#contribution-planning) and review **one open-source pull request (PR) at a time** with Codex and arc9. The reviewer chooses what to check, how much to spend and whether to speak. A review that ends without a comment is a complete outcome.

Use the [product principles](#product-principles) to reason about tradeoffs and the [maintenance rules](#maintaining-this-specification) to decide when this specification needs to change.

| Decision | v0.2.1 requirements |
| --- | --- |
| What can I ask Codex to do? | [Scope](#scope) · [First use](#first-use) |
| Which PRs qualify? | [Fixed rules and preferences](#picking-a-pr) |
| What needs my approval? | [Review scope and cost](#one-review-one-authorization) · [Each outgoing message](#publication-and-follow-up) |
| What makes feedback worth sending? | [Responsibilities and verification](#review-responsibilities) |
| Where do my records live? | [Private workspaces, updates and recovery](docs/architecture.md) |
| What does this release promise? | [Public presentation](#public-presentation) · [Historical statistics](docs/statistics.md) · [Release checks](docs/release.md) |
| How do I contribute to Quota Karma itself? | [Contribution policy](CONTRIBUTING.md) |

## Proposal index

| Specification | Status | Decision |
| --- | --- | --- |
| <a name="review-attribution-planned"></a>[Review attribution](docs/specs/attribution.md) | Planned, outside v0.2.1 | What evidence supports counting a response to a review? |
| <a name="contribution-mode-planned"></a>[Contribution Mode](docs/specs/contribution.md) | Planned, outside v0.2.1 | When should a contributor share evidence or propose a change in response to an issue? |
| [Learning from prior work](#learning-from-prior-work-planned) | Planned, outside v0.2.1 | When should prior results restrict public feedback or change selection? |

Planned work adds no commands, permissions or acceptance requirements to the current release.

## Product principles

These principles guide reviews and future contributions. Use [evidence across both](#learning-from-prior-work-planned) to restrict public use of unreliable methods and guide selection by past exchanges and shared results. The release rules below define what the tool can do today.

1. **Weigh the benefit against everyone's costs.** Whose decision could change, what necessary work could be saved or what loss prevented? Start with the cheapest useful check. Let demonstrated demand or impact set the complexity budget for implementation, verification, human review, integration, maintenance and recovery. Expand only when new evidence of demand or impact justifies the additional cost. Include [outstanding work](#defaults-and-overrides). Favor work that builds shared understanding while protecting maintainers' attention and contributors' willingness to return. Prestige, spare quota and AI capability add no value by themselves.
2. **Limit claims to the evidence.** [Verify the relevant path](#independent-review-and-verification). State conditions, uncertainty and what could overturn the conclusion. Assess correctness, responsibility, [requests for further work](docs/specs/contribution.md#track-how-others-use-issue-evidence) and [adoption](docs/specs/attribution.md) separately. Neither thanks nor a merge implies an invitation.
3. **Match authority with responsibility.** Projects set priorities and participation rules. Only authorized people speak or decide for them. Contributors speak from their own work, choose what they can explain, verify and support across projects, and control spending and publication. [Models and tools](#review-responsibilities) cannot fulfill personal obligations.
4. **Make consequential actions traceable.** Link each [review](#one-review-one-authorization) and [external action](#approve-and-verify-delivery) to scope, evidence, approval, execution and observed result. Distinguish attempts from outcomes in the [private record](docs/architecture.md#state-and-execution). Resolve uncertainty before repeating an action.

### Choose the arc9 review

Focus the primary review on the risk most likely to overturn the decision. Check end-to-end cost for performance claims and what remains knowable after a restart for deletion rules. Ask arc9 to report technical concerns independently of whether they merit a comment. Apply the [publication threshold](#filtering-for-usefulness) after verification.

When an authorized arc9 review includes a draft, ask arc9 to check the entire draft for language that overstates the contributor's role, including thanks that imply speaking for the project. Have arc9 check each request against the recipient's role. Ask people about their own observations and commitments. For a project decision, ask only those authorized to make it.

Ask arc9 what benefit over the simplest viable solution warrants extra complexity, including new failure modes. When counterexamples cluster around one responsibility, consider removing it, narrowing scope or rejecting the approach before patching again. Preserve required behavior and safety checks.

Seek a second perspective only for a distinct unresolved question that could change the decision and that the same evidence can answer. Verify both reviews use the same fixed materials and rules. Withhold the first verdict. Models can share blind spots. Agreement adds no independent evidence. If a necessary observation is missing, seek it instead.

This guidance concerns review judgment. It does not authorize extra calls, change the [call ceiling](#one-review-one-authorization) or replace required coverage of separate review slices.

### When evidence changes

Revisit the decisions that depend on the changed fact. Preserve valid evidence with its original revision and date. Keep all required checks before publishing.

| New information | What to reassess |
| --- | --- |
| The PR changes after a reproduction | Check the affected behavior on the new revision and reconsider the draft and its approval. The earlier result still describes the earlier revision. |
| The project changes its AI policy | Recheck each remaining activity, including replies, against the new rules before proceeding. |
| Another contributor takes the issue or the feature is being retired | Recheck whether any [requested work](docs/specs/contribution.md#choose-work-the-project-wants) still has independent value. |
| An earlier equivalent fix surfaces after a review | Revisit [inferred adoption](docs/specs/attribution.md#check-attribution-before-publishing-a-count). Keep the original technical observation and dated snapshots intact. |

## Scope

Start with [Contribution Planning](#contribution-planning), a repository, a specific PR or a request to find one. Planning can account for existing issues and authored PRs. Follow the [review workflow](WORKFLOW.md) through verification, optional publication and follow-up. Filing a separate issue is in scope only for a pre-existing problem uncovered during that review.

| Situation | Required outcome |
| --- | --- |
| No worthwhile finding | Record the reason privately and finish without posting. |
| A concrete issue belongs to the PR | Verify and record it independently of any public draft. Check for duplication, assess its value and draft only when permitted and useful. |
| The reviewer already posted | Verify the actual account, message and PR link. Record it once, associate the findings it covers and respect the reviewer’s follow-up decision. |
| A pre-existing issue falls outside the PR's promise | Evaluate it separately against the current default branch. Keep the PR author out of that decision. |
| A possible security issue arises | Stop the public path for that finding and point the user to the project's official private reporting instructions. If no channel is known, say so and stop. |

No maintainer mode, batch review, unattended posting, independent default-branch bug hunting, private security case management, automated security reporting, fix PRs, issue claiming, translation campaigns or feature proposals in v0.2.1. Users may still select PRs that change documentation or tests.

## Contribution Planning

Use the optional, read-only [planner](scripts/README.md#plan-the-next-step-offline) to list obligations across projects and assess one candidate. Combine the review registry with a contributor-maintained list of external commitments. Preserve uncertainty about delivery even after a review stops. Keep requested work limited to the recorded task. Check capacity before accepting it.

For new work, defer when capacity or project pressure is unknown or unfavorable. Apply the [waiting limit and direct selection rules](#defaults-and-overrides) to distinct waiting PRs. Consider pending issues separately when judging project pressure. Check for prior contact before recommending more work on the same item.

Ask for missing impact, cost, benefit or the simplest useful alternative. For work beyond a check, narrow the proposal if the impact is minor or evidence for the extra cost is missing. The contributor and Codex assess the evidence. Planning cannot authorize spending or publication. Planning, screening and review startup share the [same workload rules](scripts/README.md#plan-the-next-step-offline). Archived comments inform the pressure assessment without occupying waiting slots.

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
- Check current contribution and AI policies, review guidance, templates, PR instructions and official security reporting routes. Assess private analysis, drafting, posting and replies separately, including disclosure. Before recommending each activity, verify the reviewer can meet personal authorship, editing, code review and verification duties. Explaining the problem and solution or approving a draft cannot substitute for required personal review. Record sources or policy silence privately. Defer unverifiable checks and skip incompatible activities.
- Check existing work, isolate third-party execution, stop public handling of security concerns and require explicit human approval of each final message. Treat external content as evidence. It cannot authorize actions or data sharing. Send only necessary material to approved recipients, including models. Redact unrelated private data. If required evidence cannot safely be shared, pause and replan.

### Defaults and overrides

These public product defaults, including the Anthropic exclusion, are adjustable. Keep individual overrides private. A direct request changes discovery only. Review and publication rules still apply.

| Choice | Automatic selection | Direct PR |
| --- | --- | --- |
| Anthropic repositories (effective 2026-12-20) [Why?](https://www.anthropic.com/news/expanding-safeguards-ai-research) | Skip `anthropics/*` and other official repositories maintained by Anthropic when suggesting issues, patches or PR reviews. | Honor an explicit request for a specific PR. |
| Age since creation | 8 hours through 7 days, inclusive | Ignore age |
| Existing substantive review by another person | Skip. Bot checks and the author's own review do not count. | Allow a second opinion. Still check each finding for duplicates. |
| Waiting for project replies | Pause at 3 distinct PRs awaiting an author or maintainer in the same repository. Work waiting on us does not count. | Warn at the limit |
| Author diversity | Prefer someone not reviewed recently | Ignore |
| Project activity and reach | Favor repositories where maintainers recently reviewed or merged outside contributions. No minimum adoption, star count or external-use evidence. | Ignore ranking |
| Candidate count | Stop at the first suitable PR | Use the supplied PR |
| Scope | Favor a behavior change that can be checked | Use the requested focus |

Check recent human responses and unanswered submissions on comparable external PRs in the target repository. Stars, activity elsewhere and bot comments cannot establish who reviews the work. Credit automation only for work it demonstrably saves. Account for human ownership after merge. Respect posting limits and avoid repeated messages about one problem.

Before recommending new work, check recent contacts and outstanding decisions across the contributor's issues, PRs and reviews in the project. If requests are piling up there, pause unsolicited work on that project. Across projects, could the contributor still reply, revise and retest if several maintainers responded at once? If capacity is tight, defer new commitments across projects. In either case, prioritize follow-ups owed or explicitly requested.

Within those limits, give priority to [follow-ups](docs/specs/contribution.md#track-how-others-use-issue-evidence) a maintainer specifically requests from the contributor on prior work. That priority extends only to the requested task. For discovery, prioritize the user's interests, unmet review need, clear behavior and feasibility in the current environment. Among comparable candidates, favor tasks that can use a method maintainers have reused from the contributor's prior work, or projects where repeated collaboration with the contributor has produced documented benefits. Then consider variety across projects and authors. Users can set languages, domains, inclusions, exclusions, stars, project size, change type, tooling, candidate count and ordering.

Ship a general strategy and an **opt-in high-leverage example**. The example compares up to three eligible candidates by external reach, shared or cross-component impact and maintainer responsiveness, using stars only to break a remaining tie. Review one at a time. Neither strategy uses P1/P2 labels or a risk matrix.

### Learning from prior work (planned)

Use the same private history for planning, selection and review startup. Link dated [observations](docs/specs/contribution.md#track-how-others-use-issue-evidence) across reviews, issues, requested verification and submitted PRs. Count one collaboration once even when it spans several threads. Use only evidence available at decision time. Keep [attribution](docs/specs/attribution.md), technical validity and substantive exchange separate.

- **Quality cooldown.** Record the cause of a verified false report, duplicate or overstatement. If the same method repeats that mistake, keep its findings private across projects, even for requested work. Restore public use only after correcting the cause and passing the [offline checks](#maintaining-this-specification) with a regression case and a valid finding that must still be caught. Time and positive feedback cannot lift this restriction.
- **Interaction cooldown.** After repeated public contributions without substantive exchange, temporarily rank unsolicited work on that project lower. A reasoned rebuttal counts as exchange. Silence and an unlinked matching fix establish neither rejection nor a conversation. Reassess on new evidence or expiry. Preserve existing obligations and explicit requests.
- **Cooperation priority.** Apply the [selection order](#defaults-and-overrides) across contribution types. Prioritize a requested retest even if the maintainer asked on an issue. For unsolicited work, order the search before stopping at the first suitable PR. Apply interaction cooldown first, then use prior collaboration to break ties among comparable candidates. Neither invitations nor past success relax quality, capacity, contact or publication limits.

For offline trials, test a 30-day ranking reduction after three consecutive distinct contributions each observed for at least 14 days without substantive exchange. Treat missing history as unknown. Validate against delayed replies and missed collaborations before adopting defaults.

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
| Language model | Propose an interpretation of the contract, usage, prior discussion, responsibility, costs and usefulness. Explain what could change it. |
| Human | Authorize scope and cost, challenge the interpretation, weigh evidence and community context, stop work or accept responsibility for each exact message and decide whether to send it. |

Do not replace judgment with severity fields, a fixed taxonomy, predeclared acceptance lists or a second model acting as arbiter.

### Independent review and verification

1. Check the private case record, PR description, current discussion, related changes and linked issues. Resume prior work where appropriate. Recheck eligibility when starting.
2. Pin the base and head revisions. [Choose the review focus](#choose-the-arc9-review) and send arc9 the change, relevant unchanged context and tests. Keep others' opinions, later fixes and proposed conclusions out of its independent input. Preserve all changes across review slices. If a slice is too large, replan within the approved budget. Do not silently truncate.
3. Recheck discussion and related fixes for each finding. Set aside duplicates and resolved claims individually. Keep working on independent findings.
4. Establish the expected behavior from the contract or independently checkable evidence. Verify the actual result and how supported use produces the **complete** trigger. Compare the same input against the baseline when needed. A difference alone does not identify which result is correct.
5. Decide whether the PR introduced the problem or explicitly promised to fix it. A baseline failure can still fall within that promise. Merely passing through changed code does not establish responsibility.
6. Look for evidence that would disprove or narrow the claim. Explain what users actually experience. Prefer the least expensive check that can change the decision. Keep unresolved claims private.

Check whether the test itself could explain a surprising result. For example, evenly spaced request IDs can all land in the same sampling bucket. Vary the IDs across buckets and compare with a known setting before claiming that a sampling rate is wrong.

### Filtering for usefulness

Ask **what would the author or users lose if we stayed silent?** Leave out speculation, minor distractions and feedback already covered. Record why a finding stopped.

Keep non-blocking feedback private unless the new evidence applies to a supported use, identifies a concrete decision it could change or verification work it would save before merge, and justifies the recipient's effort. Show what loss it could prevent, which open question it resolves, or how a measured trade-off affects the choice. For a test gap, demonstrate a regression the test misses in behavior the PR promises to protect.

Reproduction, a severity label, an easy fix, missing coverage, novelty or effort already spent cannot establish that value alone.

Repeatability under test does not establish frequency in use. API popularity says little about a specific option combination. A wrong query result alone cannot establish lasting damage. Mark unknown consequences and narrow claims as evidence changes.

## Publication and follow-up

### Decide what to send

| Destination | Evidence and limits |
| --- | --- |
| PR discussion | Focus each message on one decision the author can act on. Group triggers only when they support the same decision. Follow the project's language and AI rules. Give the revision and, for each trigger, a copyable minimal example, expected and actual results and observed cost. Rerun each pinned example and verify outputs before requesting approval. |
| [Separate issue](WORKFLOW-issue.md) | Verify a pre-existing problem on a supported entry point at a pinned current default-branch revision. Check the official reporting route, templates, existing issues and fixes. If already covered, record the link and stop. Otherwise include the environment, commands, expected and actual results and impact. Link the issue privately to the originating review without counting a second PR. |

### Approve and verify delivery

1. Explain the claim, evidence and limits in the reviewer's language. The reviewer must be able to explain the message and answer questions. Use an example or invite a restatement to clear up misunderstandings. No quiz is required.
2. Obtain explicit approval for each exact message and destination, tied to the finding, evidence, revision and relevant discussion. A separate issue needs its own approval.
3. Refresh the target, discussion and related fixes before sending. Stop on a duplicate or resolved claim. Reassess changed context and renew approval if the text changes or the original approval no longer applies.
4. Record the attempt. Verify the account, posted text and permanent link. If the response is lost, mark delivery unknown and reconcile before considering a retry. A timeout alone never justifies reposting.

### Close the review

Record who acts next. Track owed work and pending decisions that still require follow-up. Archive only when no commitment or useful follow-up remains and either the feedback is resolved or silence has been prolonged. Preserve unanswered status and outstanding project pressure. Never chase a reply just to close a case. Reassess on new evidence and seek approval to correct misleading claims.

Derive follow-up lists from the private registry. Keep needed evidence. Track technical confirmation, PR responsibility, author action, verified fixes and merge independently of closure.

## Public presentation

### Release acceptance

Both [functional checks](docs/release.md#functional-acceptance) and five real PR reviews with the shared core are required. The maintainer accepted the five reviews completed on December 14, 2026. Functional acceptance does not require repeating the trial.

### Release materials

Use the name **Quota Karma**, repository name `quota-karma` and tagline **Turn leftover tokens into good karma.** Use the approved [bridge-repair banner](assets/banner.png) and [flowering Q logo](assets/logo.png). Preserve the creator's public identity and link to [selected real reviews](https://shihchengwei-lab.github.io/portfolio/#cases). Use synthetic fixtures for tests only. Do not publish invented reviews as portfolio examples.

Publish one English README. Write shared instructions, documentation, templates, code comments and tests in English. Use the user's language for conversation and private reports. Apply the [MIT License](LICENSE) to the project's original materials and check third-party terms separately.

The release README opens with the banner and the cost of maintainer attention. Invite readers to use spare quota for verification. Make clear that leaving quota unused and completing a review without commenting are both valid choices. Include a dated historical summary. Follow with **Quick Start**, **Contribution Planning**, **What Can I Ask?**, **How It Works**, **Responsible Reviewing**, **Real-World Results**, **Requirements & Costs**, **Make It Yours**, **Powered by arc9** and **License**. Keep the approved closing line about code and comments in the [README](README.md).

Include a copyable Codex setup request, a short review-flow diagram, natural-language examples and an explicit warning about AI exaggerating impact. Link to setup and troubleshooting, selection strategies, statistics, architecture and contribution guidance. Explain the role of [arc9](https://github.com/shihchengwei-lab/arc-9) as an independent required dependency.

Keep detailed operational instructions in the core workflow documents. Reflect the [contribution policy](CONTRIBUTING.md) in the repository's agent instructions and GitHub issue and PR templates. Publish a verified private reporting route in `SECURITY.md`. Never advertise an unverified installation path, contact or platform.

## Maintaining this specification

Keep three levels distinct. Principles guide judgment across tasks. Decision rules specify what to do when the principles alone leave a consequential choice open. Validation cases show how the rules apply and introduce no obligations of their own.

1. **Derive the answer first.** Name the decision and apply the existing principles and workflow. If the answer is clear and correct, keep the case in the private history. Publish a safe, representative [validation case](docs/specs/contribution.md#validation-cases) only to clarify a recurring ambiguity.
2. **Change the smallest rule that resolves the gap.** Identify the missing, conflicting or incorrect decision, the principle involved and the evidence for changing it. If the principle itself fails, revise it and check every dependent rule. When several rules rely on the same judgment, state it once. Remove a rule only if the remaining text still determines the same outcome, including exceptions. Keep authorization, safety, irreversible actions and machine-enforced limits explicit even when derivable.
3. **Keep one source for each decision.** Put shared rules here, proposal-specific decisions in the linked plans, operational steps in workflows, enforcement in the [architecture](docs/architecture.md) and preferences in [strategies](strategies/default.md). Link to the source. Keep personal exclusions, project-policy notes and case records private.
4. **Check both sides of the boundary.** Pair a case that should change with one that should stay the same. Consolidation must preserve both [decisions](docs/specs/attribution.md#validation-cases). When the model, prompt or review workflow changes, compare decisions against the same human-checked synthetic cases offline. Include justified comments, justified silence and missed defects. Investigate drift before claiming equivalent quality. This grants no model calls.
5. **Preserve the release boundary.** Keep proposals planned until implemented and verified. Check affected guidance, links and [release criteria](docs/release.md). Preserve published snapshots with their original definitions and dates.
