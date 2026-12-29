# Recover or record delivery

## Delivery recovery

Run `pending-deliveries` offline to find unresolved destinations, accounts and prepared IDs. Use the same `pr_workflow.py --workspace WORKSPACE` prefix as for publication. These commands never post.

| Original action | Check after a timeout or interrupted readback |
| --- | --- |
| PR review comment | `reconcile PR_URL` |
| New issue | `issue-reconcile --prepared ID` |
| Evidence on an existing issue | `issue-comment-reconcile --prepared ID` |

Recovery checks the recorded author, destination, exact message (allowing CRLF/LF differences) and issue title where applicable. It accepts one matching permalink. No match, multiple matches or a failed lookup leave the attempt pending. Check again later. Older issue attempts use the same commands.

Only with independent evidence that GitHub did not accept the write and explicit user confirmation, add `--not-sent EVIDENCE --user-event REFERENCE` to the check. An empty search alone is insufficient. A matching delivery blocks cancellation. Confirmed non-delivery releases the reservation and retires the approval. Prepare the message again and obtain fresh approval before another send. Ordinary community chat stays outside this workflow.

## Manual comments

For active reviews, [check the whole answer](../WORKFLOW.md#check-the-whole-answer) before registration. Recording the last known open finding can complete the review even without `--close`. When the reviewer says they posted, read `discussion PR`, match the actual message to the reviewed issue and select its permalink. Use the returned `discussion_digest` and repeat `--finding` for each observation covered by this comment. One example after the common prefix is `record-comment PR --url LINK --discussion DIGEST --finding FIRST --finding SECOND --close`.

The command reads GitHub again and checks the account, destination and exact text, allowing line-ending differences. It never posts, requests approval, or runs a model. If delivery from an earlier tool attempt is uncertain, use `reconcile`. If several messages could match, obtain the correct link. Leave off `--close` for follow-up. Closing requires all remaining review work to be settled. A completed review can receive a later comment even without a matching finding ID. Repeating the same registration preserves the original record.
