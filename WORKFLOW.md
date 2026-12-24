# Review one pull request

Follow the [fixed rules and preferences](SPEC.md#picking-a-pr). Use [the core commands](scripts/README.md) with the private workspace. The project owner decides whether to invite AI participation. The reviewer decides whether to speak.

## 1. Choose and agree

If the contributor uses a private commitments list, refresh it and [plan the next step](scripts/README.md#plan-the-next-step-offline) before discovery and check the candidate again before recommending it. Assess cross-project capacity, current tasks and archived comments in the target repository. Resolve stale or incomplete context with the contributor, including external workload when only the registry is available. Reassess changed contacts at startup. Keep all screening and authorization steps below.

Start with [general discovery](strategies/default.md) unless the user selects another strategy. Check the official repository, contribution guide, AI policy, templates, applicable PR instructions and private reporting route. Keep policy sources and dates private. Distinguish checks for private analysis and public comments. Record verified silence as such. Defer if you cannot check. Respect prohibitions and skip work you cannot perform under the rules.

Screen the PR. Check existing cases, its description, discussion, linked issues and related fixes. For an existing case, inspect its status and follow up rather than adding a duplicate. Explain the proposed change and the behavior worth checking. No bug prediction is required.

Before recommending a review, explain what decision it could change and the cheapest useful check. Apply the [complexity budget](PRINCIPLES.md) without relying on the project's name. Include the cost of obtaining missing evidence. Check comparable external PRs for actual human responses and unanswered work. Leave the next reviewer's identity open and credit only demonstrated automation savings. If the benefit cannot justify the work, narrow the question or stop before requesting quota.

Before starting, use [`arc9-settings`](scripts/README.md#arc9-handoff) to read the model, effort and tier selected by the installed runner. Present these with the PR, scope, likely calls, maximum calls and material build costs. Wait for explicit approval. Store its reference and the exact revisions. If any material term changes, stop and obtain renewed approval. Never guess remaining subscription quota.

## 2. Check independently

Plan complete coverage of the pinned change. Assign each changed file once. For each slice, explain which outcomes, failures, stale states, variants and orderings apply. Record the applicable [review questions](SPEC.md#choose-the-arc9-review) as named obligations, including end-to-end cost for performance claims and evidence available after restart for deletion rules. Include direct dependencies and tests needed to interpret the change. Replan incomplete material instead of truncating the diff.

Use `arc9-run` for the issued slice. It reserves one attempt before dispatch, including on a retry. Keep other reviewers' opinions, guessed severity, private notes and later answers out of the arc9 input. For an authorized second perspective, check that the materials digest and final “Shared review criteria” block match across requests. Only the independent question should change. Treat the returned analysis as hypotheses. Settle only the questions actually answered by matching material. Track each finding independently.

## 3. Decide what helps

Recheck discussion, referenced issues and related fixes against each observation. Drop resolved points and repeated information. Identify what remains new about any open problem and look for evidence that would disprove it.

- What supported behavior should the user get? Establish it independently of the test output.
- Can a real caller produce the entire trigger? Repeating a synthetic case says nothing about normal frequency.
- Did this change introduce the discrepancy, or explicitly promise to fix it? Compare the same input on the base when needed. For unrelated existing defects, follow [the issue path](WORKFLOW-issue.md).
- What cost did you actually observe? A widely used component does not tell you how many users hit this path. Do not extrapolate a local error into downstream damage.
- What would waiting cost users? Keep that judgment separate from [whether to comment](SPEC.md#filtering-for-usefulness). Which decision could the new evidence change now, or what verification would it save the author? Keep weak, speculative or distracting points private, even if technically correct.

Do not assign severity scores. If a possible security concern arises, stop that public path immediately. Give the user the official private reporting instructions when available. Do not post, manage a private case or reproduce sensitive details in public records. Use the referral action for a result with no remaining public work.

## 4. Verify and obtain approval

Use an isolated build for the exact revision. Check available disk space and warn about significant downloads, CPU or time. Limit retries. Keep account credentials and personal directories outside the build. Preserve a minimal, rerunnable example and its expected and actual outputs privately. If isolation or evidence is unavailable, withhold the comment.

Record the technical finding before deciding whether to speak. Save expected and observed results independently of any draft. If the project restricts AI communication, follow its rules and keep the finding private. Use `kept_private` when no public action remains.

When permitted, prepare an [author-facing draft](PR-comment-template.md) for the proposed message. Check usefulness, duplicates and policy for every included claim. The tool verifies each example separately. The human checks meaning, usefulness, disclosure obligations and final wording. Record their explicit decision for that exact draft only.

Before sending, refresh the target and repeat the checks. A changed revision, context, claim or output requires reassessment. If the approved text needs revision, prepare it again and obtain fresh approval. After a send, verify the account, text and permanent link. Never retry uncertain delivery. Use reconciliation.

## 5. Finish and follow up

Settle every result. For a useful review without a public comment, save the reason and conclude. For a comment, record who acts next. Keep follow-up evidence even after the review itself finishes. If later evidence materially changes a public claim, seek approval for a correction.

When the reviewer posts personally, [verify and record their comment](scripts/README.md#manual-comments). Link the findings it covers. If they ask to close, archive it after remaining review work is settled. Do not send a second message or infer an author response.

Use the case registry for state. Rebuild the private lists from it. Record technical confirmation, attribution, author's action and verified repair independently. Archive when there is no further follow-up, regardless of merge status. Do not delete user files or evidence that another open question still needs. Stop after this PR.
