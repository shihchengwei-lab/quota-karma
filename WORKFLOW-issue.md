# A pre-existing bug uncovered during a review

Only use this path when evidence places the problem outside the reviewed change and its explicit promises. If responsibility is uncertain, keep the question open. Do not prospect for unrelated bugs on the default branch.

1. Check the project's current issue policy, AI rules, reporting route and template. If this may be a security concern, stop and point the user to official private guidance. Never create a public report for it.
2. Check open and closed issues, related changes and fixes. If another report covers it, save the link privately and stop.
3. Pin the current official default-branch revision. Reproduce with a supported operation in isolation. Use a minimal example and check the expected result independently. A failure only on the PR or an older revision is insufficient.
4. Ask whether a report would save maintainers time. If it would, prepare a separate draft with revision, environment, commands, input, expected and actual results, and verified impact. Show the exact draft and destination. PR approval is unrelated.
5. Obtain separate explicit approval and recheck the revision, discussion and duplicates before submission. A change invalidates the affected evidence or draft. If delivery is unclear, reconcile without resending.

The current core has no issue publishing command. Do not use the PR comment command as a workaround. Keep the originating PR reference and any separate follow-up in the private workspace. Never count an issue as another PR review.
