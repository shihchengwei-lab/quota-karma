# Product principles

**Mission.** Use spare AI capacity to help open-source projects make better decisions with less effort. Make reliable evidence easy to find, verify and reuse. Save maintainers work by taking on tasks contributors can see through.

These principles guide design and tradeoffs across reviews and contributions. Only the [current specification](SPEC.md) defines supported behavior and approval requirements. Principles alone grant no authority to act.

1. **Weigh each optional step against stopping.** Given what people already know and are doing, whose decision could improve, what loss could be prevented or what necessary work could be saved? Proceed only if the expected gain outweighs the added costs across all participants. Ignore effort already spent. Prestige, spare quota and AI capability add no value by themselves.

   **Severity guides how urgently a defect needs attention. The expected net benefit of sharing new information determines whether a comment is worthwhile.** A serious problem may already be covered. A small discrepancy can settle an open design question.

   Start with the cheapest useful check. Let demonstrated demand or impact set the complexity budget for implementation, verification, human review, integration, maintenance and recovery. Expand only when fresh evidence of demand or impact warrants it. Account for outstanding commitments, displaced work and contributors' willingness to return. If the step pays off only under optimistic estimates of maintainer attention, narrow it or stop.

2. **Share useful evidence and limit claims to what it shows.** Verify the relevant path. State conditions, uncertainty and what could overturn the conclusion. Collaboration compounds when shared knowledge or reusable checks make the next decision better or less costly. Count that benefit when you can identify what others can reuse and how. When public sharing is permitted and worthwhile, give the decision maker evidence others can reuse, such as a minimal example or regression test. Assess correctness, responsibility, requests for further work and adoption separately. Neither thanks nor a merge implies an invitation.

3. **Match authority with responsibility.** Projects set priorities and participation rules. Only authorized people speak or decide for them. Contributors speak from their own work, choose what they can explain, verify and support across projects, and control spending and publication. Models and tools cannot fulfill personal obligations.

4. **Make consequential actions traceable.** Link each review and external action to scope, evidence, approval, execution and observed result. Distinguish attempts from outcomes in the private record. Reuse dated evidence while it still applies. Resolve uncertainty before repeating an action.
