# Contact limits

## Optional contact cooldown

Keep a single private contact ledger for the workspace. There is no default waiting period. Enable it with one JSON block in the selected strategy. This example uses illustrative values.

```cooldown
{"hours":48,"days":7,"limit":3,"ledger":"contacts.json"}
```

Create the ledger as a JSON array before enabling the rule. Seed it from verified interactions across repositories. A missing or invalid ledger stops selection and delivery. A record looks like this.

```json
{"login":"writer","target":"https://github.com/example/lib/pull/4","at":"2026-01-03T13:22:10Z","kind":"initial","source":"https://github.com/example/lib/pull/4#issuecomment-101"}
```

- Use GitHub login, original UTC time and a verified source. Record one initial approach per recipient and thread. For an outside reply or invitation, first record `reply` or `invited` with its exact thread, recipient and evidence. Apply [contact scope](../SPEC.md#contribution-planning).
- Keep the ledger current for outside activity and renamed accounts. On manual comment registration the core records the PR author and explicit mentions. Check imported times against the original comment if it was edited. Do not treat a PR author's activity on someone else's submission as an approach by you.
- Use `plan --candidate URL --author LOGIN` and include `author` in shortlist items. Refresh from GitHub before screening. Screening and review startup check the PR author even for direct links. A fresh decision uses the later of the most recent contact plus the interval and the Nth most recent plus the rolling window. At the exact expiry time that contact no longer blocks a new approach.
- Preflight and publication recheck the recipient. The PR author and explicit @mentions count. For issues addressed to a specific person without a mention include `recipient` in the approved report. General issues without a recipient add no contact. The body scan skips fenced examples and matched single-line backtick spans. Check quoted prose, HTML and indented examples manually because they can still count.
- Immediately before sending, the core reserves new contacts under the workspace lock. A pending entry blocks further approaches until [delivery recovery](delivery.md#delivery-recovery) confirms the contact or releases an unsent reservation.
