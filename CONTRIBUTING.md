# Contributing to Quota Karma

**AI-assisted contributions are welcome.** Quota Karma was built with AI. It would be a little awkward if we didn't let you use it too.

Use whichever tools help you. You can submit work generated entirely by AI if you understand it, verify it and personally approve what you submit. You do not need to edit a line by hand, disclose AI use or name your model. Be ready to answer questions and correct mistakes.

This policy covers contributions **to Quota Karma**. When reviewing another project, follow that project's rules, including any limits on AI and disclosure requirements.

## What helps

| Contribution | What to include |
| --- | --- |
| Bug report | The smallest steps that reproduce it, the expected behavior and what happened instead. |
| Fix or review | The specific behavior affected, why it matters and evidence someone else can check. Include a regression test when practical. |
| Workflow misjudgment | A sanitized example of inflated impact, wrong attribution, duplicate feedback or a missed problem. Explain what would change the decision. |
| Platform support | OS and tool versions, the steps you tried, what worked and what remains untested. Linux and macOS reports are especially useful. |
| Documentation or selection strategy | Who it helps, what changes for them and an example they can follow. |
| New feature or large rewrite | Discuss the need and tradeoffs in an issue before investing in implementation. |

Check for existing work first. Focus on one problem, state what you verified and identify any gaps. Small fixes can go straight to a PR. Please skip style-only churn, unattended posts and batches of low-value reports.

Keep private case records, third-party review materials, credentials and sensitive details out of public threads. For a security concern, stop and follow the [private reporting instructions](SECURITY.md). Do not post reproduction details publicly.

**Spend your tokens freely. Spend other people's attention carefully.**

## Maintaining the specification

Keep three levels distinct. Principles guide judgment across tasks. Decision rules specify what to do when the principles alone leave a consequential choice open. Validation cases show how the rules apply and introduce no obligations of their own.

1. **Derive the answer first.** Name the decision and apply the [product principles](PRINCIPLES.md) and [current requirements](SPEC.md). If the answer is clear and correct, keep the case in the private history. Publish a safe, representative [validation case](docs/proposals/contribution-mode.md#validation-cases) only to clarify a recurring ambiguity.
2. **Change the smallest rule that resolves the gap.** Identify the missing, conflicting or incorrect decision, the principle involved and the evidence for changing it. If the principle itself fails, revise it and check every dependent rule. When several rules rely on the same judgment, state it once. Remove a rule only if the remaining text still determines the same outcome, including exceptions. Keep authorization, safety, irreversible actions and machine-enforced limits explicit even when derivable.
3. **Keep one source for each decision.** Use [SPEC](SPEC.md) for observable requirements and exceptions, [workflows](WORKFLOW.md) for sequence, the [tool guide](scripts/README.md) for commands and [architecture](docs/architecture.md) for enforcement. Keep ranking strategies in [strategies](strategies/default.md), release acceptance and presentation in [release checks](docs/release.md#release-acceptance) and unapproved changes in [proposals](docs/proposals/README.md). Route tasks from [AGENTS.md](AGENTS.md). Link to the owning section instead of copying its rules. Keep personal exclusions, project-policy notes and case records private.
4. **Check both sides of the boundary.** Pair a case that should change with one that should stay the same. Consolidation must preserve both [decisions](docs/proposals/attribution.md#validation-cases). When the model, prompt or review workflow changes, compare decisions against the same human-checked synthetic cases offline. Include justified comments, justified silence and missed defects. Investigate drift before claiming equivalent quality. This grants no model calls.
5. **Preserve the release boundary.** Keep proposals separate until the maintainer approves the change and the implementation or workflow passes verification. Move only the verified requirements into the target release specification, update its entry points and retire the promoted text from the proposal. Keep unverified parts planned. Check affected guidance, links and [release criteria](docs/release.md). Preserve published snapshots with their original definitions and dates.
