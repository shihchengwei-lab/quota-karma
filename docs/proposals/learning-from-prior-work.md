# Learning from prior work

[Proposal index](README.md) / [Product principles](../../PRINCIPLES.md)

Planned, outside v0.2.1. Restrict unreliable methods. Use past exchanges and shared results to estimate where another contribution could save work. Silence alone cannot establish its value or cost.

## Decision rules

Use the same private history for planning, selection and review startup. Link dated [observations](contribution-mode.md#track-how-others-use-issue-evidence) across reviews, issues, requested verification and submitted PRs. Count one collaboration once even when it spans several threads. Use only evidence available at decision time. Keep [attribution](attribution.md), technical validity and substantive exchange separate.

- **Quality cooldown.** Record the cause of a verified false report, duplicate or overstatement. If the same method repeats that mistake, keep its findings private across projects, even for requested work. Restore public use only after correcting the cause and passing the [offline checks](../../CONTRIBUTING.md#maintaining-the-specification) with a regression case and a valid finding that must still be caught. Time and positive feedback cannot lift this restriction.
- **Interaction cooldown.** After repeated public contributions without substantive exchange, temporarily rank unsolicited work on that project lower. A reasoned rebuttal counts as exchange. Silence and an unlinked matching fix establish neither rejection nor a conversation. Reassess on new evidence or expiry. Preserve existing obligations and explicit requests.
- **Cooperation priority.** Apply the [selection order](../../SPEC.md#defaults-and-overrides) across contribution types. Prioritize a requested retest even if the maintainer asked on an issue. For unsolicited work, order the search before stopping at the first suitable PR. Apply interaction cooldown first, then use prior collaboration to break ties among comparable candidates. Neither invitations nor past success relax quality, capacity, contact or publication limits.

- **Preference suggestions.** Show the user a possible preference, the observations behind it and a plausible alternative explanation. Separate what the user chose from what the search offered and how maintainers responded. Flag missing selection data. Preserve opportunities to explore other projects. Only the user can confirm a preference and authorize a change to their private strategy. Until then, the suggestion has no effect on ranking.

## Offline validation

Test a 30-day ranking reduction after three consecutive distinct contributions each observed for at least 14 days without substantive exchange. Treat missing history as unknown. Validate against delayed replies and missed collaborations before adopting defaults.

Compare repeated choices across varied offers with the same history produced by a restricted search. Only the first supports a claim of relative preference. Neither changes the strategy automatically.
