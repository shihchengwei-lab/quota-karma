# v0.1.0 release checklist

**December 14, 2026 · Pre-release.** The [five-review requirement](../SPEC.md) is satisfied. Functional acceptance remains open.

| Local check | Observed result on December 14 |
| --- | --- |
| Offline tests | 109 passed on Windows with Python 3.12.10 and 109 on Ubuntu under WSL with Python 3.12.3. Check the [six GitHub Actions jobs](https://github.com/shihchengwei-lab/quota-karma/actions/workflows/tests.yml) for the candidate commit. |
| Windows development setup | A fresh copy and empty workspace with spaces and non-ASCII paths passed setup twice, case validation and startup. This used existing tools on the same machine. |
| Ubuntu development setup | Blocked. Codex and Docker passed in a login shell. The installer could not find `gh`. Pointing it at the existing arc9 installation passed the materials check, but the Linux Codex configuration lacked an explicit model. |
| Windows arc9 integration | One live call with synthetic input and simulated GitHub data. Follow-up checks covered retained findings, manual comment registration and a delayed replay. |
| Historical figures | Distinct PR counts, recorded outcomes and percentages reconciled. All 64 technical confirmations passed case-by-case evidence review. Four rely on fixed-version local reproductions without maintainer confirmation. |

The [installer tests](../tests/test_installation.py) cover setup, reminders, activation and recovery with synthetic data. Local tagged clones exercise the [installation procedure](setup.md) before the first public release. These checks do not establish live review readiness. The release checks below remain open until independently verified.

The [arc9 bridge tests](../tests/test_arc9_bridge.py) and [workflow tests](../tests/test_workflow.py) run offline. To repeat the live integration check, obtain a separate call budget, use an isolated synthetic case and compare the [handoff](../scripts/README.md#arc9-handoff) with an independent local result. Confirm the saved answer survives a restart and that an exhausted budget blocks dispatch. Keep the evidence private and exclude the synthetic case from the trial.

[Product specification](../SPEC.md) · [Workspace and updates](architecture.md) · [Reporting rules](statistics.md)

A first-time user should be able to give Codex the repository link, set up an isolated workspace and finish a useful review. Before the first public release, test a local release candidate in a clean environment. Keep the working private installation available throughout validation.

Use synthetic data for public tests. Keep real review records, case links, personal paths and detailed evidence in the private workspace. A checked box requires an observed result. Record the tested revision, platform, result and any gaps. Retest affected checks after changes.

## 1. Functional acceptance

### Setup, updates and privacy

- [ ] Starting from the README alone, complete a clean setup on Windows and Linux. Exercise Codex, arc9 and Docker end to end on each. Test a path containing spaces and non-ASCII characters.
- [x] [All six jobs passed](https://github.com/shihchengwei-lab/quota-karma/actions/runs/49188756353) on December 14 at `4f5e7ef`. Each ran 109 offline tests on Windows, Ubuntu or macOS with Python 3.11 or 3.12. Only Windows has live arc9 evidence. Hands-on macOS coverage remains unverified.
- [ ] Repeat initialization, interrupt it, then resume it. Existing settings, strategies and cases survive. Missing prerequisites produce useful instructions. The local check makes zero model calls and no public posts.
- [ ] Write a case from outside the core directory. All case files stay private. Missing or overlapping workspace paths stop writes. A core update changes no personal preferences.
- [ ] Simulate an offline release check, a check before seven days, a due check and an update during review. Confirm reminders only, no unattended installation and no switch during a review.
- [ ] Migrate an isolated copy of existing data. Compare identities, counts, history, states, links, pending work and readable lists. Force an update or migration failure and verify the previous core and data still work together.

### Selection and authorization

- [ ] Test the default age boundaries, prior human reviews, the three-PR waiting limit and author diversity. Apply natural-language overrides and the optional high-leverage strategy. Verify selection without a pre-existing bug hypothesis or severity score.
- [ ] Exercise automatic and direct selection. Direct input bypasses discovery preferences and warns at the waiting limit. Neither path accepts closed, merged, draft or ineligible-author PRs, or overrides incompatible project policy.
- [ ] Verify no match ends cleanly. Starting requires single-PR approval. Verify the displayed arc9 settings match its effective configuration. Exhaust the approved call count, retry and resume. No additional call or second PR starts without permission.
- [ ] Check disk and build constraints. Simulate failed or costly builds. No silent unisolated fallback, unbounded retry, unrelated cache deletion or loss of active evidence.

### Review, posting and recovery

- [ ] Pin both revisions, reconcile all changed paths and reject stale, incomplete or mismatched arc9 results. Confirm the independent review input excludes earlier opinions and later answers.
- [ ] Exercise no finding, a duplicate, a confirmed discrepancy and a claim contradicted by evidence. Resolve each independently. Check for exaggerated frequency, unsupported downstream harm, missing real triggers and wrong PR attribution.
- [ ] Reproduce a relevant finding and prepare a copyable draft. Verify the tool reruns the case and compares actual output. Reject mismatched results, unverifiable claims and drafts without enough evidence.
- [ ] Route a review-derived pre-existing bug to a separate issue assessment. Check current default-branch evidence, duplicate reports, approval and separate tracking. Do not initiate an independent bug search.
- [ ] Use synthetic input to verify a security concern stops public handling and leads only to official reporting guidance. Exclude it from public examples and statistics.
- [ ] With simulated delivery, test missing approval, changed text, changed revision, intervening feedback, changed evidence and a lost response. Block stale or duplicate posts. Reconcile an unknown outcome without resending.
- [ ] Interrupt and resume an active review. Preserve pending findings, distinguish incomplete from complete, follow a response and close when no further action remains. Confirm the PR may still be open and unmerged.

Use private historical replays where a relevant case exists. Include false alarms, counterevidence from authors, confirmed issues and valid findings that would waste the author's time. Historical replays are separate from the five live reviews. Obtain approval before additional model calls.

## 2. Use the new core on five real PRs

- [x] **5/5 real reviews accepted on December 14, 2026.** Four reviews ended without a comment. The reviewer posted one comment manually. All five have private records. The maintainer accepted the trial before functional acceptance was complete.

Verify both automatic and direct selection during functional acceptance. Recheck affected behavior after fixes without repeating the full trial.

Screened-out candidates, stopped sessions, historical replays and synthetic tests do not count. All five reviews may end without a comment. Author response, acceptance, fixes, merges and any particular confirmation rate are unnecessary. Fix problems encountered during the trial and repeat affected checks. Preserve the previous workflow until the transition is verified.

## 3. Before making the project public

- [ ] Check the final release files and Git history for private material, personal paths, unapproved excerpts and generated case data. Confirm third-party rights, MIT notices and artwork provenance.
- [x] Reconcile the historical figures with their definitions, including case-level confirmation evidence. All 64 confirmations passed review on December 14, 2026. Publish only reviewed aggregates and the existing portfolio link.
- [ ] Check English documentation, working links, images, setup instructions, contribution policy and the official private reporting route. Confirm documented behavior, costs and platform claims match observed results.
- [ ] Verify both preceding phases and record remaining limitations. Obtain explicit authorization before making the repository public or publishing a GitHub Release. A completed checklist does not publish anything.
