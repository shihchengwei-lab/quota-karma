# Draft and send approved messages

## Before writing

Use `brief --report FILE` without a positional PR argument before composing the body. Keep the assessed PR fields. Supply `kind` (`pr` or `issue`), `policy`, `evidence` and a private `brief`. Use `evidence.kind` of `static` or `tested` and name the supporting record in `evidence.basis`. For an issue, use its own policy, tested evidence, `head_commit` and one target (`repository` for a new issue or `issue` URL for a reply). Include observed results for a new issue or `evidence.files` for an existing issue. An example for a maintainer decision follows.

```json
{
  "brief": {
    "reader": "maintainers",
    "purpose": "project_decision",
    "decision": "Should the next release keep the current write format?",
    "tradeoff": "The reader fix also changes the default writer format.",
    "next_action": "If older readers must remain compatible, I can test an explicit write version."
  }
}
```

Choose the role `author`, `reporter`, `maintainers` or `contributors`. Choose `evidence` to inform a decision without requiring a reply, `offer` for a step you can take, or `project_decision` to ask maintainers about a `tradeoff`. Follow the returned guidance and [check the wording](../SPEC.md#decide-what-to-send). The agent judges the facts and actual wording. The program checks the supplied choices and evidence references.

Both steps reject a prewritten body. A preview and each direct preparation check for matching records in `.review-state/feedback/`. Keep the input fields in the later report. For a combined PR comment assess each claim and use the same brief for all. No identifier copying is required. Recheck changed facts or discussion before briefing again. Wording alone can reuse the brief but always requires approval of the new text.

## AI disclosure

After the [brief](#before-writing), add `body` and use `draft --report FILE` for a preview. Derive evidence from completed work. The preview cannot authorize delivery. Static reviews get a review-only footer. A verified PR replay adds testing credit. Verified issues credit analysis and testing.

Only when the project requires naming a tool or model, add `"disclosure": {"source": "policy URL", "requirement": "name the tool", "tool": "OpenAI Codex"}` to `policy` before approval. The core inserts the name into its fixed line. If another format is mandatory, stop until supported. Old drafts with missing, hidden, duplicate or inconsistent footers need fresh preparation and approval.

Apply [approval and delivery rules](../SPEC.md#approve-and-verify-delivery) to the selected path. On uncertain delivery switch to [recovery](delivery.md#delivery-recovery).

### PR comment

Check the [replay requirements](experiments.md#replay-requirements).

After the [first report](findings.md#first-report) and [brief](#before-writing), include the exact preview in `comment.draft`, the fenced example in `comment.snippet` and the isolated replay in `verification.replay`. Use `prepare`. Keep the technical evidence unchanged. A revised plan, discussion or message does not create another observation. Each prepared version needs its own approval.

For a combined message use `prepare PR --finding A --report a.json --finding B --report b.json`. Pair IDs and reports in order. Each report supplies its own reproduction and justification, with the same full draft, policy and discussion. Show the entire message and every finding. Use the first ID with `--finding` for approval, preflight and publication of the whole message. Replacing or withdrawing any member cancels the shared draft. Recheck all remaining findings before preparing another message.

`prepare` renders the footer in every report. Show the returned draft. Record explicit consent with `approve PR --finding ID --prepared ID --user-event REFERENCE`, then `preflight PR --finding ID` and `publish PR --finding ID`. A static preview cannot replace a required replay.

### Existing issue comment

To reply to an existing unassigned issue, use `issue-comment-prepare --report FILE`. Include the tested issue preview fields, its exact rendered `draft`, `evidence.files` (private material paths), the full `issue` URL, `head_commit`, `security` set to `non_security` and `duplicate_check`. Confirm policy compatibility and inspect the discussion, claims and related PRs. Check the returned destination, account and text against the user's approval. Use `issue-comment-publish --report FILE --prepared ID --user-event REFERENCE` only with that approval. It rechecks the snapshot, evidence hashes and cooldown, then verifies the posted comment.

### New issue

Check the [replay requirements](experiments.md#replay-requirements).

For new GitHub issues use `issue-prepare --report FILE` with the checked `repository` (owner/name), `title`, `body`, `security` (`non_security`), `duplicate_check`, `policy`, `head_commit` (default branch), and the same `verification` object with isolated replay as for a PR. Show the exact destination, title and body. After separate explicit approval, recheck the project rules and duplicates. Use `issue-publish --report FILE --prepared ID --user-event REFERENCE`. It repeats the replay, checks the revision, records the attempt and reads the posted issue back.
