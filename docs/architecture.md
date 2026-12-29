# One core, separate private workspaces

[Product specification](../SPEC.md) · [Release checks](release.md)

An update should replace shared tools without replacing a user's preferences or review history. The maintainer uses the same tools as everyone else. Only the core location and personal data differ.

## Ownership of files

`review_value.py` owns the marginal review value decision used by shortlist and startup. `ReviewStore` owns the accepted pre-spend assessment and copies it into each attempt receipt. Assessment registration compares caller-supplied evidence references with current discussion and local answers; it never stamps a new version onto an old judgment. The shared reservation path rechecks these references before either managed dispatch or manual handoff. Historical sessions need no migration to remain readable; a future attempt needs a current assessment. The agent remains responsible for the substantive evidence judgment.

| Location | Contents | Who changes them |
| --- | --- | --- |
| Public core | English instructions, workflows, templates, default and high-leverage strategies, Python tools, tests, synthetic fixtures, docs and artwork | The project through development or an installed release |
| Private workspace | A small instruction file pointing to the core, personal settings and preferences, case history, local evidence, reports and update state | The user and tools acting for that workspace |
| arc9 installation | Model settings, reasoning effort, service tier and independent review execution | arc9, managed separately |

Resolve the core from its installation or development checkout. Resolve the workspace explicitly from the user's chosen location. Check that the resolved directories are separate, including links and aliases. If the workspace is missing, invalid or overlaps the core, stop before writing and offer setup. Never default a private write to the tool directory or to an arbitrary current directory.

The workspace instruction file loads the core rules and adds personal preferences. Settings hold mechanical choices such as the core location, optional language and strategy path. A personal strategy can reference a built-in strategy and describe only the differences. Neither settings nor a personal strategy can disable fixed rules.

### Layout

For new installations follow the [setup and recovery guide](setup.md). Each stable release occupies its own tag-named folder inside the core home. Development uses the checkout itself. Both run the same [review commands](../scripts/README.md). Setup never adopts an unrelated directory of personal reviews.

```text
<active core>/
  VERSION                   Tool version, independent of the case schema
  AGENTS.md                 Task entry points for Codex
  PRINCIPLES.md             Design tradeoffs
  SPEC.md                   Current decision rules
  WORKFLOW.md               Review sequence
  WORKFLOW-issue.md         Issues derived from a review
  PR-comment-template.md    Author-facing message template
  strategies/
    default.md
    high-leverage.md
  scripts/                  Setup, review and case tools
  tests/                    Synthetic fixtures and checks
  assets/                   Banner and logo
  docs/                     Setup, strategies, statistics and design
```

```text
<private workspace>/
  AGENTS.md                 Entry point to the shared core
  settings.json             Local installation and preferences
  strategy.md               Personal selection instructions
  review-cases.json         Authoritative case record
  commitments.json          Optional list of work outside the review registry
  PR-review-log.md          Cases awaiting follow-up
  PR-review-archive.md      Closed cases
  PR-review-no-comment.md   Reviews with no public comment
  review-materials/         Inputs and working evidence
  repro/                    Minimal reproducible examples
  .review-state/            Local execution and recovery state
  backups/                  Original files before a data migration
  reports/                  Private snapshots and retrospectives
```

Keep private inputs out of the public repository, packages, example data, continuous integration and release logs. An ignore file is a fallback against accidental copies. Start with fresh public history. Never import the original private history or unsanitized reports, case identifiers, project exclusions, third-party patches, machine-specific paths or personal credentials.

## Setup and readiness

1. The user supplies the repository URL to Codex and asks it to install Quota Karma. Codex defaults to the latest stable GitHub Release. A developer may point to an existing checkout instead. Keep these paths on the same workflow.
2. On Windows, offer `~\.local\share\quota-karma` for the core and `~\Documents\Quota Karma` for the private workspace. Here `~` means the user's home directory. Use equivalent user-owned paths on Linux and macOS. Respect custom locations, spaces, non-ASCII names and existing workspaces.
3. Detect the OS and check Python, Git, Codex, GitHub CLI and account readiness, arc9 compatibility and a working Docker environment. Reuse existing tools and authentication. Explain missing prerequisites, ask before installing software or changing the environment and let the user handle sign-in. Do not store credentials in the project.
4. Python initializes only missing workspace content. Default to the general strategy and the conversation language. Repeating setup or resuming a failed step must preserve existing settings, strategies and cases. If a file conflicts, explain the conflict rather than replacing it silently.
5. Run a local check with synthetic data. Confirm paths, permissions, available tools and the ability to read and write isolated test state. Spend no model calls on this check. Never send a public message. Report what is ready, what is blocked and where to open the workspace.

Keep platform-specific code at the OS boundary. Prioritize Windows and Linux end-to-end testing. Report macOS automation and hands-on coverage separately. Do not promise compatibility with other agents.

## State and execution

[ReviewStore](../scripts/review_session.py) is the only writer during review. It selects the active case, applies changes, validates the whole registry and checks the generation under lock before committing. It returns a reservation only after the write succeeds. Repeating an unchanged operation preserves the generation where the operation supports replay.

| Responsibility | Owner |
| --- | --- |
| Stable PR URLs, content digests and session IDs | [Review identity](../scripts/review_identity.py) |
| Slice coverage and all-or-nothing plan revisions | [Review plan](../scripts/review_plan.py) |
| Authorization, call budget, material reservations and result checks | [Review execution](../scripts/review_execution.py) |
| Evidence obligations, triage and completion | [Review progress](../scripts/review_progress.py) |
| Finding identity and revision history | [Review findings](../scripts/review_findings.py) |
| Draft references, approval and comment validation | [Review comments](../scripts/review_comments.py) |
| Read-only snapshots, stored facts and registry validation | [Review registry](../scripts/review_registry.py) |

Use `load_registry` for validated history and `active_session` for a detached session snapshot. These readers can run without the writer or the arc9 runner. The existing command interface and stored record format are unchanged.

For the three [public delivery paths](../scripts/delivery.md#delivery-recovery), `delivery.py` owns the attempt identity, per-destination lock, single POST, matching rules and contact settlement. The review store keeps PR attempts with their findings. `issue_delivery.py` reads old and new attempt/receipt pairs in the existing issue directories. The pending list reads these records directly. Each path keeps its own preparation and approval checks. A failed readback leaves the attempt available for another read. A failure saving a receipt after contact settlement can repeat the settlement without counting another contact.

[Candidate lists](../scripts/discovery.md#browse-candidates-in-batches) stay in private `review-materials/candidates/`. The list ID covers the total, block size and ordered content IDs of every block. Reads verify the index and only the blocks needed for the requested positions. Storage boundaries are independent of batch size. No candidate becomes a case through browsing.

[Planning, screening and review startup](../scripts/planning.md#plan-the-next-step-offline) derive repository workload from the registry and the contributor's external `commitments.json`. Only `plan` requires the file. Active and tracked reviews belong to the registry. Reject conflicting current entries by repository and number. Archived public comments supply historical context independently of current obligations.

[Compact output](../scripts/discovery.md#compact-results) saves the full planning or screening response by content ID under private `review-materials/plan/` or `review-materials/screen/`. Discussion views use the existing full snapshots and digests. Offline reads verify the saved content and PR where applicable. Fresh checks never take workload, eligibility or permission from an output copy.

**One case per primary PR.** Use one writer for the case record. Derive tracking, archive, no-comment lists and statistics from it. Keep follow-ups and related issue references attached to the original case. Keep technical confirmation, PR responsibility, author action, fix verification and merge status distinct.

[Selection evidence](../scripts/discovery.md#selection-evidence) lives under private `review-materials/selection/`. Each immutable record binds one PR to the original screen ID, the full discussion digest, file versions and checked facts. Each fact keeps its own source digests. New observations preserve those digests until the fact is explicitly checked again. Startup uses the same file inventory it compared. Selection notes stay outside independent review materials and the case registry.

[Project evidence](../scripts/planning.md#project-evidence) stays separate from the registry in the private `review-materials/project-evidence/` directory. Each note binds the target and source repository identities, source branch, exact path, file content ID, executable bit, kind and scope. Each check reads fresh repository and tree metadata, sharing lookups only within that invocation. A new commit with the same file can reuse a note. The original date and pinned link remain on disk. The agent determines which sources and scopes apply.

A review session ties the PR, base, head, plan, change coverage, issued materials and accepted results together. Reject stale or mismatched results. Track open questions per finding. Finishing one finding must not discard another. Complete the review only after coverage, findings and uncertain publication attempts are resolved. Preserve unfinished work after interruption. Distinguish screened out, stopped by user, historical completion unknown and completed. Discussion can remain open after the review itself finishes.

The writer derives each check's status from the active plan and the evidence in accepted results. A result consumes its bundle. Findings point to their source results, so each result's list of findings follows from those links. A decision that there was no finding needs its own explanation. The registry and command output still include the derived fields for compatibility. Reject inconsistent copies on load and regenerate them on save. Return detached snapshots to readers.

Each slice needs an accepted independent result, even when all five checks are inapplicable. A plan can explain why a check does not apply, but it cannot establish that a review ran. Completion records when the last outstanding work was resolved. Reconciliation may confirm delivery after a user stops a review. Preserve the stop decision and record the publication without resuming the review or sending again. Only the current session supplies the case's stop reason and time. Earlier sessions keep their own decisions.

Check compatibility before switching cores. A registry with a completed slice that never received a result fails validation even if an older core allowed it. Conversely, an older core may reject a stopped review whose last outstanding delivery was later confirmed. Preserve the original registry and investigate the affected session before switching. Never invent a missing result.

A technical finding pins the observed discrepancy and its supporting obligations. Its identity excludes the draft and publication decisions. Store a private disposition when appropriate. Session comments reference findings. One approval covers the ordered references, full text, policy, discussion snapshot and each replay recipe and receipt. Rerun every check before sending. A manual comment records verified delivery without implying tool approval or a send attempt. It can link zero or more findings.

Each [finding revision](../scripts/findings.md#finding-revisions) names a predecessor by session and observation ID. Links only go forward within a PR and cannot split or join chains. The first observation identifies the problem and the latest supplies its current evidence. A previous approval stays attached to the versions and wording it covered. Revising one member makes the entire draft ineligible for delivery. A new session keeps earlier sessions and posted comments intact.

`feedback.py` evaluates [comment usefulness](../scripts/findings.md#first-report) independently of permission to draft. It saves private records under `.review-state/feedback/` keyed by their contents. A PR assessment binds the claim, revisions, discussion and observed results to the review session when one exists. A [brief](../scripts/drafts.md#before-writing) binds that assessment or issue destination to the evidence, policy, reader, decision and next step.

Preview and preparation check the records before replay or delivery work. Wording can change under the same brief. When saving a PR draft, `ReviewStore` derives each brief reference from the checked inputs. Managed reviews can only register new observations in the technical format. Older records retain their original approval and reconciliation data.

Workflow 2.3 reads 2.2 records in place. Preserve old report digests, approvals, pending attempts and manual links. Saving the new session comment format marks the registry 2.3 so older writers refuse it.

Record the authorized scope and arc9 call budget before execution. Reserve an attempt before dispatch so a restart or concurrent command cannot spend it twice. Keep review authorization separate from each message approval. Preserve a pending delivery across a crash until the service record can be checked.

Build and rerun third-party code in isolation at the recorded revision. Keep private directories and account credentials outside that environment. Check available space, dependencies and significant download or build costs before expensive work. Bound retries and report when checks cannot run. Never switch to an unisolated run just to finish.

Save the minimum evidence needed for follow-up before removing disposable, tool-created artifacts. Retain evidence shared with active findings or issues. Reuse compatible dependencies when practical. Do not purge unrelated caches or user files. Never include private security material in public output or aggregate reports.

## Updates and recovery

Codex retrieves the tagged checkout and summarizes the release notes. The [setup command](../scripts/setup.py) verifies the source and local readiness. The workspace's `core_path` selects the active folder. A release installation also pins the repository, tag and commit in `settings.json`. A workspace without a release pin uses its development checkout.

- At workspace startup, check for a stable release when seven days have elapsed since the last check. Only notify. Do not install automatically, run a background scheduler or interrupt a review. If offline, preserve the working installation and accurately report an unverified update status.
- On a user-requested update, explain relevant changes, check compatibility and defer switching while a review is active. Do not replace development checkouts or update arc9 implicitly.
- Track tool version separately from case schema version. Check the new core before switching. Back up affected data before migration and validate the migrated copy. Preserve case identities, counts, states, evidence references, pending actions and historical uncertainty. Never infer approval from a draft or successful delivery from an attempt.
- Activate only a verified core and compatible data together. On failure, leave or restore the previous working pair. Preserve personal settings and strategies. Explain any step that still needs attention.

Activation shares the case writer's lock. It reads the current registry again after the external checks. A writer from an older core must reload the workspace after a switch. If no data changes, activation replaces only the settings file in one operation. Existing lists must agree with the registry.

The supported case format is schema 3 with workflow 2.2 through 2.5. New registries use 2.5. Runtime supplements need at least 2.4. The first finding revision advances an older registry to 2.5 so earlier tools cannot silently count its versions as separate problems. Reading existing data does not add links.

Migration supplies a missing writer generation as zero and regenerates the [follow-up outcome](../scripts/follow-up.md#follow-up-responsibility) for older records marked `confirmed` only when the technical result already confirms it. It validates the new projection and compares every other field, including responsibility and evidence. Conflicting records block the update. Compatible files stay byte-for-byte intact.

Before changing live data, the updater verifies byte-exact private backups and marks the operation pending. A failed switch restores the previous pair. After a process interruption, the pending marker blocks ordinary use until `recover` restores the pair. Recovery stops if a file no longer matches either recorded version. Unknown formats require a tested migration before activation.

## Transition from the original workflow

Build and test the new core with synthetic data first. Validate an isolated copy of the existing workspace and compare its case history before switching the maintainer's workspace. Keep the existing private setup usable through validation. Point it to the development checkout for the five-review trial. Retire duplicate tools only after successful verification, with recoverable backups and permission for any destructive cleanup. Preserve the original private history outside the public core.
