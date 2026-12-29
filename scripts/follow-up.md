# Case tracking and completion

## Follow-up responsibility

Use `review_cases.py --workspace WORKSPACE check` to inspect the registry and lists. Use `refresh` in place of `check` to rebuild lists after an interrupted update. Handwritten views are never replaced. The `stats` command emits only counts, percentages and the snapshot time.

Use `dispose PR --finding ID --disposition kept_private` for a private finding. After the [whole-answer check](../WORKFLOW.md#check-the-whole-answer), run `complete PR` and inspect `status PR`.

For a PR with a verified public comment, use `review_cases.py --workspace WORKSPACE update-lifecycle PR --next-action none` when no work remains. Use `author_or_maintainer` to wait or `reviewer` when you owe a response. Update only the facts that changed. See `--help` for the other fields.

The next actor determines both the list and the compatibility field `outcome`. No actor means archived and `closed`. Either actor means tracked and `pending`. An older command may supply a matching outcome as a consistency check. Technical confirmation, author action, fix verification and review completion are separate. A new public comment reopens archived follow-up unless explicitly closed. Recording the same comment again leaves responsibility unchanged unless you explicitly close it.
