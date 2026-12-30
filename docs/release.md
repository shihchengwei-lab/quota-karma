# Quota Karma release checks

[Installation](setup.md) · [Automated tests](https://github.com/shihchengwei-lab/quota-karma/actions/workflows/tests.yml) · [Counting rules](statistics.md)

## Release acceptance

Check the [current product contract](../SPEC.md) against the [functional checks](#functional-acceptance) and the [release materials](#release-materials). The required five real PR reviews with the shared core were accepted on December 14, 2026. Do not repeat that trial for routine functional acceptance.

## v0.15.0 · Check whether older issues still need help

An optional [demand window](../scripts/planning.md#current-issue-demand) applies to both individual plans and shortlists. Before sampling response rates, the planner checks older issues for a recent maintainer request or a report of current user impact. Unchecked evidence prompts a clarification. A checked issue with no qualifying signal drops out of the shortlist.

The [update from v0.14.0](setup.md#user-requested-update) requires no migration or new dependencies. Existing strategies keep their behavior unless they set `demand_days`. Older search snapshots may need the issue creation date in the candidate file. Review eligibility and existing obligations are unchanged.

## v0.14.0 · Broaden discovery and explain search coverage

Discovery can rotate repositories and check PR authors and prior reviews in batches. The [exploration queue](../scripts/discovery.md#explore-before-ranking) keeps the original search positions and records which candidates still need evidence.

An empty shortlist now reports what was checked. The [comparison record](../scripts/ranking.md#compare-a-shortlist) distinguishes unfinished work and budget limits from an exhausted search or a lack of additional review value. Existing searches without coverage records show unknown coverage.

The [update from v0.13.0](setup.md#user-requested-update) keeps the eligibility rules, private strategy and case registry compatible. No migration or new dependency is required.

## v0.13.0 · Read guidance by task

The [task table](../AGENTS.md#load-by-task) directs Codex to the sections needed for the current action. Read the shared rules once and reuse unchanged sections. The [command index](../scripts/README.md#command-index) keeps previous bookmarks working and links to 11 focused guides.

The [update from v0.12.0](setup.md#user-requested-update) keeps the same commands, private strategy format and registry. No migration or new dependency is required. [Guide tests](../tests/test_guides.py) check links, examples and shared review inputs.

## v0.12.0 · Separate review decisions from registry writes

The [review core](architecture.md#state-and-execution) separates planning, execution, evidence, comments and registry reads. ReviewStore remains the sole writer during reviews. Read-only tools can inspect history without loading the writer or the arc9 runner.

When a plan revision changes several slices, the entire revision must pass validation before any slice changes. A rejected revision leaves the original plan and digest intact in memory and on disk.

The [update from v0.11.0](setup.md#user-requested-update) keeps the command interface and registry format unchanged. No migration or new dependency is required.

## v0.11.0 · Recover interrupted GitHub deliveries

Use `pending-deliveries` to find unresolved PR comments, new issues and comments on existing issues. [Delivery recovery](../scripts/README.md#delivery-recovery) checks GitHub for a unique match and settles the contact reservation without posting again. An empty search leaves the attempt pending. Confirming non-delivery requires independent evidence and an explicit user decision. Another send requires fresh approval.

The [update from v0.10.0](setup.md#user-requested-update) reads existing attempts and receipts in place. Contact limits and approval requirements still apply. No new dependency or record conversion is required. Ordinary community chat remains outside this workflow.

## v0.10.0 · Track public reviews by who acts next

Set `--next-action` to `author_or_maintainer`, `reviewer` or `none`. The [follow-up rules](../scripts/README.md#follow-up-responsibility) now derive the tracking list and outcome from that choice. A completed review can still await a reply. Closing follow-up preserves technical confirmation, author action and fix verification. An explicit conflicting outcome is rejected.

The [updater](setup.md#user-requested-update) backs up the original registry and settings before converting legacy `confirmed` outcomes. It requires existing technical confirmation and checks that the next actor and all other case facts survive. Conflicts stop the update for inspection. Compatible registries stay unchanged. No new dependency is required.

## v0.9.1 · Apply the same AI policy checks in every search mode

Previously, a submission-only search or an individual plan could accept a proposal that a combined search deferred. [Planning and shortlisting](../scripts/README.md#compare-a-shortlist) now defer new issue-backed submissions before response sampling when AI submission permission is missing, unknown or blocked. For older assessments, check the project rules and record `policy.submit` as `allowed` or checked `silent` when applicable.

Reviewing another author's PR still requires only the applicable review and comment permissions. Existing follow-up requests keep their original scope. The [selection tests](../tests/test_adoption.py) and [planning tests](../tests/test_planning.py) cover both paths. The [update from v0.9.0](setup.md#user-requested-update) requires no registry migration or new dependency.

## v0.9.0 · Check for prior reviews before opening diffs

[Discovery](../scripts/README.md#before-reading-diffs) flags prior reviews and compares revisions, discussion and related PRs. Check missing context before drawing conclusions. Matching revisions and file count allow a saved selection to reuse file evidence during discovery. Final review startup still checks the full inventory.

The [candidate](../tests/test_candidates.py) and [selection](../tests/test_selection_handoff.py) tests cover paging, stale screens, revised code and discussion-only changes. All 246 offline tests passed on Windows and Ubuntu under WSL with Python 3.12. The [update](setup.md#user-requested-update) from v0.8.0 requires no migration or new dependency.

## v0.8.0 · Count each finding once and track adoption separately

When evidence changes, [link the revision](../scripts/README.md#finding-revisions) to the same problem or explain why it is independent. The current version counts once, even across reviews of the same PR. Earlier evidence and approvals stay on record. Revising any finding in an unsent draft requires fresh approval for the whole message.

An author can reproduce a problem without adopting a change. The [statistics](statistics.md#counting-rules) retain the historical action rate and report adoption separately. With cooperation preferences enabled, only adoption gives a project priority for new work. A request applies to the specific task.

The [revision](../tests/test_finding_revisions.py), [delivery](../tests/test_workflow.py) and [ranking](../tests/test_adoption.py) tests cover repeated evidence, independent findings, changes to approved drafts and responses with no fix. All 243 offline tests passed on Windows and Ubuntu under WSL with Python 3.12. See [format compatibility](setup.md#user-requested-update) before linking historical findings.

## v0.7.0 · Decide whether to comment before drafting

The [first report](../scripts/README.md#first-report) explains whether to comment on the PR, assess a separate issue, keep the finding private or gather missing evidence. A finding can be useful even when project policy prevents a public draft.

Before writing a PR comment, an issue or a reply, Codex [identifies the reader, decision and next step](../scripts/README.md#before-writing). A project decision also needs a tradeoff for maintainers to weigh. The core checks the plan against the evidence before preview and preparation. The reviewer judges the wording. Publication still requires separate approval.

[Feedback](../tests/test_feedback.py), [workflow](../tests/test_workflow.py) and [disclosure tests](../tests/test_disclosure.py) cover both useful and unwarranted comments, missing or stale plans, changed evidence and combined findings. All 233 offline tests passed locally on Windows with Python 3.12. The [upgrade](setup.md#user-requested-update) requires no registry migration or new dependency.

## v0.6.1 · Close resolved reviews without inventing follow-up work

An author's fix report no longer implies another acceptance test or tracking until merge. The [closure rule](../SPEC.md#close-the-review) requires an explicit request, an existing commitment, or an evidence-backed unresolved concern before adding that work. Keep author-reported repair separate from independent verification; an unverified repair can still be archived. Existing commitments on self-authored PRs remain in force.

This is a workflow clarification, not an automated judgment of whether a concern is substantive. [Planning tests](../tests/test_planning.py) verify that a closed, unverified repair produces no new task and that recorded requests, promises and concrete concerns remain pending. All 221 offline tests passed locally on Windows with Python 3.12, without model calls. No registry migration or dependency change is required.

## v0.6.0 · Assess review value before spending

Review selection and startup now require an assessment of the additional evidence the review would provide. Before each arc9 attempt, both dispatch paths check that the assessment matches current discussion and prior answers. An unanswered question alone does not justify its cost; an empty shortlist may end the search. These checks enforce recorded judgments, not their substantive truth.

[Value tests](../tests/test_review_value.py), [shortlist tests](../tests/test_adoption.py) and [workflow tests](../tests/test_workflow.py) cover missing evidence, no worthwhile finalist, direct selection, changed discussion, reused assessments, new answers and renewed quotas. All 220 offline tests passed locally on Windows with Python 3.12. No model calls were used.

This release also includes cross-repository contact cooldowns, separate submission/review comparisons and approved replies to existing issues. [Upgrade instructions](setup.md#user-requested-update) preserve compatible history. Existing sessions remain readable, but future arc9 attempts require the new value assessment. Older shortlist inputs without it defer review candidates.

## v0.5.0 · Comparing contribution opportunities

[Shortlist tests](../tests/test_adoption.py) cover separate response windows for submissions and reviews, incomplete samples, private preferences, cache reuse and a first run without history. [Planning](../tests/test_planning.py) and [workflow](../tests/test_workflow.py) checks cover eligibility and delivery controls. No registry migration is required for the [shortlist tool](../scripts/README.md#compare-a-shortlist).

## v0.4.0 · Deciding what to test and recording the results

[Planning tests](../tests/test_planning.py) check whether the proposed experiment can change a comment decision. [Workflow tests](../tests/test_workflow.py) cover adding evidence while preserving the original review and pending replies, keeping unverified checks open, and rejecting mismatched revisions and invalid batches.

Read the [upgrade guidance](setup.md#user-requested-update) before adding evidence to an existing workspace.

## v0.3.0 · Several findings, one comment

Each example is replayed independently. One approval covers the entire message. The [workflow tests](../tests/test_workflow.py) cover changes to one finding, manual delivery of a subset, uncertain delivery after a timeout, reordered JSON fields and reuse of older approvals. All 135 offline tests passed locally on Windows with Python 3.12.

[Upgrade guidance](setup.md) covers when a 2.2 registry starts requiring a 2.3 reader. Historical approvals and manual links stay in place.

## v0.2.1 · Consistent waiting limits

The [workflow tests](../tests/test_workflow.py) check that planning, screening and review startup count the same waiting PRs, including changes between selection and startup. They cover missing and invalid lists, legacy PR links and fresh requests on archived cases. The [planning tests](../tests/test_planning.py) verify that reopening a review counts it once. The registry format is unchanged.

All 129 offline tests passed on Windows with Python 3.12 in a clean candidate checkout. See [CI by commit](https://github.com/shihchengwei-lab/quota-karma/actions/workflows/tests.yml) for platform results.

## v0.2.0 · Contribution Planning

The [planning tests](../tests/test_planning.py) cover the private list, existing review history, waiting limits, direct selection and the cost of new work. [Session tests](../tests/test_review_session.py) cover unresolved delivery after stopping a review. All 123 offline tests passed locally on Windows in the development tree and a separate simulated installation. See [CI by commit](https://github.com/shihchengwei-lab/quota-karma/actions/workflows/tests.yml) for platform results.

Historical replays checked that a small reporting fix with ongoing maintenance was narrowed and a requested benchmark stayed scoped to that task. Simulated new work was deferred under project or contributor pressure. These checks exercise decisions given human assessments of cost, capacity and impact.

## v0.1.0 · Historical checks

### Platform coverage

| Environment | Verified on December 14, 2026 |
| --- | --- |
| Windows | Fresh checkout in a path with spaces and non-ASCII characters, repeated setup, startup, live arc9 review and Docker replay through WSL. |
| Ubuntu under WSL | A fresh checkout passed repeated setup, startup and Docker replay. Quota Karma and arc9 ran under Ubuntu with the Windows GitHub CLI and Windows Codex 0.177.4. The live review returned the expected results and the saved case passed validation. The native Linux CLI could not access the requested models with the test account. |
| macOS | Automated tests only. No hands-on installation or live review. |

[Six jobs](https://github.com/shihchengwei-lab/quota-karma/actions/runs/49188905560) each passed 109 offline tests on Windows, Ubuntu and macOS with Python 3.11 and 3.12. The tests simulate model calls and public delivery. A successful setup check cannot guarantee that the next model call will succeed.

## Functional acceptance

The following checks document the v0.1.0 baseline. The v0.2.x checks above cover planning and shared workload calculations.

### Setup and updates

- [x] [Installation tests](../tests/test_installation.py) exercised interrupted setup, recovery, missing tools, the seven-day reminder, offline checks and deferred updates during a review.
- [x] [Workspace tests](../tests/test_workspace.py) covered external commands, overlapping folders, missing paths and preservation of user files. Compatibility checks on two isolated registry copies preserved every byte and all three generated views. Synthetic migration failures restored the previous version and data.

### Selection and review

- [x] [Selection tests](../tests/test_selection.py) covered age limits, prior reviews, waiting limits, direct links, eligibility and policy. A live direct-link check accepted an eligible PR and rejected an ineligible one. Neither started a review. Five live reviews used automatic selection.
- [x] Manual selection checks covered an empty shortlist and a user-specified wider age range. For otherwise equal candidates the default favors a new author. The optional strategy favors documented downstream reach before considering stars. These judgments belong to the reviewer.
- [x] [Session](../tests/test_review_session.py) and [arc9](../tests/test_arc9_bridge.py) checks covered pinned revisions, complete change coverage, omitted context, stale results, changed settings, timeouts, resumption and exhausted budgets. Only scoped materials reached the independent reviewer.
- [x] [Docker checks](../tests/test_repro_runner.py) covered unavailable images, wrong revisions, timeouts and output limits. An isolated synthetic count returned three instead of two on both platforms. Reporting four instead caused verification to fail. The reviewer checks disk space and build cost before committing resources.
- [x] Historical checks separated duplicates, pre-existing behavior, disputed triggers and verified discrepancies. A review-derived issue was tracked independently from its PR. [Issue assessment](../WORKFLOW-issue.md) requires current default-branch evidence, duplicate checks and separate consent.

### Delivery and recovery

- [x] [Workflow tests](../tests/test_workflow.py) exercised private findings, no finding, private referrals, copyable drafts, manual comments and closure independent of merge. Simulated delivery rejected missing approval, changed wording, new feedback, changed evidence and duplicates. A separate revision change check blocked delivery. A lost response required reconciliation before further action.
- [x] Five distinct PR reviews were accepted on December 14. Four stayed private and the reviewer posted one comment manually. No additional public posts were made for acceptance.

## Release materials

Use the name **Quota Karma**, repository name `quota-karma` and tagline **Turn leftover tokens into good karma.** Use the approved [bridge-repair banner](../assets/banner.png) and [flowering Q logo](../assets/logo.png). Preserve the creator's public identity and link to [selected real reviews](https://shihchengwei-lab.github.io/portfolio/#cases). Use synthetic fixtures for tests only. Do not publish invented reviews as portfolio examples.

Publish one English README. Write shared instructions, documentation, templates, code comments and tests in English. Apply the [MIT License](../LICENSE) to the project's original materials and check third-party terms separately.

The release README opens with the banner and the cost of maintainer attention. Invite readers to use spare quota for verification. Make clear that leaving quota unused and completing a review without commenting are both valid choices. Include a dated historical summary. Follow with **Quick Start**, **Contribution Planning**, **What Can I Ask?**, **How It Works**, **Responsible Reviewing**, **Real-World Results**, **Requirements & Costs**, **Make It Yours**, **Powered by arc9** and **License**. Keep the approved closing line about code and comments in the [README](../README.md).

Include a copyable Codex setup request, a short review-flow diagram, natural-language examples and an explicit warning about AI exaggerating impact. Link to setup and troubleshooting, selection strategies, statistics, architecture and contribution guidance. Explain the role of [arc9](https://github.com/shihchengwei-lab/arc-9) as an independent required dependency.

Keep detailed operational instructions in the core workflow documents. Reflect the [contribution policy](../CONTRIBUTING.md) in the repository's agent instructions and GitHub issue and PR templates. Publish a verified private reporting route in `SECURITY.md`. Never advertise an unverified installation path, contact or platform.

### Historical checks

- [x] [Historical figures](statistics.md) were reconciled, including all 64 technical confirmations. The five live reviews are separate.
- [x] The repository history was checked for private case data, personal paths and contact details. The two approved illustrations carry OpenAI generation metadata. The original materials use the [MIT license](../LICENSE). Codex, arc9, GitHub CLI and Docker are separate dependencies.
