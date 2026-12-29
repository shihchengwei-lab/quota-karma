# General discovery

Apply the [marginal review value gate](../SPEC.md#marginal-review-value) before ranking reviews. No personal history or custom strategy is required. A lone eligible candidate still needs useful additional evidence worth its cost; stopping is a valid result.

For an unspecified activity, follow the [two searches](../scripts/README.md#compare-a-shortlist) and compare the finalists. Ask what the user wants to help with only if the request needs clarification. Use the [selection criteria](../SPEC.md#picking-a-pr) to identify a behavior worth checking.

Translate the user’s preferences into private [screening options](../scripts/README.md#plan-the-next-step-offline). Use the same preferences through review startup.

Apply the [discovery order and defaults](../SPEC.md#defaults-and-overrides). Use [high-leverage discovery](high-leverage.md) only when selected.

When given a PR URL, use direct selection. Do not add a search or rank it against unrelated PRs. Mention any pending-reply warning. Continue with the [review workflow](../WORKFLOW.md#1-choose-and-agree).

Check the [private contact cooldown](../scripts/README.md#optional-contact-cooldown) before new approaches. It applies across repositories and is independent of project-level waiting limits.

For general discovery, order candidates before screening them individually. Compare candidates of similar value using [the shortlist tool](../scripts/README.md#compare-a-shortlist) after checking the planning gates. Keep issue-backed submissions and review opportunities separate. Use the private strategy for type priorities and exclusions.

1. With no domain preference, sample across organizations, projects and kinds of change. If the first results repeat recent work, broaden the search beyond those sources before choosing. Compare brief descriptions with recent projects and authors. A narrow eligible pool is fine. Do not impose quotas or file-count limits.
2. Prioritize user interests, unmet need, a clear behavior to verify and local feasibility. Among technically comparable candidates, consider recent human responses. Show prior cooperation separately. Apply type priorities, response bands and cooperation preferences only when configured in the private strategy.
3. Break remaining ties in favor of underrepresented projects and authors and concrete interactions worth checking, such as recovery after a partial write or compatibility across components. A suspected defect is unnecessary.
4. Check the first suitable candidate in this order against the full [selection workflow](../WORKFLOW.md#1-choose-and-agree). Move on if it fails. Stop at one qualifying PR.
