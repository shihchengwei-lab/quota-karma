# A pre-existing bug uncovered during a review

Enter from [verification](WORKFLOW.md#3-verify-each-finding) only after establishing that the problem falls outside the change and its explicit promises. If responsibility is uncertain, keep the question open.

1. Check [project evidence](SPEC.md#reusing-project-evidence) for the official issue route, policy and template. Apply the [fixed rules](SPEC.md#rules-no-strategy-can-override).
2. Use the [separate issue criteria](SPEC.md#decide-what-to-send) to check open and closed reports, related changes and fixes. Reproduce on the pinned default branch in isolation. Independently establish expected behavior. A result from the original PR alone is insufficient.
3. If the report qualifies, follow [drafting and approval](WORKFLOW.md#4-prepare-and-deliver) using the [new issue commands](scripts/drafts.md#new-issue). Recheck the revision and [reassess changes](SPEC.md#when-evidence-changes) before submission. If the required route is unsupported, stop. Record the link and follow-up against the originating review.
