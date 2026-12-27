# A pre-existing bug uncovered during a review

Enter from [verification](WORKFLOW.md#3-verify-each-finding) only after establishing that the problem falls outside the change and its explicit promises. If responsibility is uncertain, keep the question open.

1. Check [project evidence](SPEC.md#reusing-project-evidence) for the issue activity. Apply the [fixed rules](SPEC.md#rules-no-strategy-can-override) to the project's issue policy, reporting route and template. Stop public handling of any security concern.
2. Check open and closed issues, related changes and fixes against the [separate issue criteria](SPEC.md#decide-what-to-send). Save a duplicate link privately and stop if covered.
3. Pin the current official default branch. Reproduce in isolation and independently check expected behavior. A PR-only or historical result is insufficient.
4. Decide whether to report under the [separate issue criteria](SPEC.md#decide-what-to-send). If the report would not save maintainers time, stop. Apply the [draft checks](SPEC.md#decide-what-to-send), including any [authorized arc9 review](SPEC.md#choose-the-arc9-review). Show a separate draft and destination. Obtain [explicit issue approval](SPEC.md#approve-and-verify-delivery), then recheck policy, value, revision, discussion and duplicates. [Reassess changes](SPEC.md#when-evidence-changes) before submission.
5. For a GitHub issue use [issue-prepare and issue-publish](scripts/README.md#ai-disclosure). Show the exact prepared title, body and destination for approval before sending. If the required route is unsupported, stop before sending. Confirm delivery or reconcile without resending. Record the link and follow-up privately against the originating review.
