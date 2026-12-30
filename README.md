![Quota Karma — Turn leftover tokens into good karma. A boy watches from a tree and writes in a ledger as a traveler repairs a bridge where flowers and thorns grow together.](assets/banner.png)

<p align="center"><sub><em>Meet <a href="assets/quill.md">Quill</a>, the Keeper of Karma. He keeps track of both the flowers and the thorns.</em></sub></p>

# Quota Karma

**Your AI quota may go unused. A maintainer's time never does.**

If you have spare tokens, use them to check a change in an open-source project you use. Quota Karma guides Codex through one pull request (PR) at a time. It gets an independent review from [arc9](https://github.com/shihchengwei-lab/arc-9) and helps you test the finding against both versions of the code.

You don’t have to use up your quota or leave a comment. Sometimes the most useful outcome is finding out you were wrong before anyone else has to investigate.

Before spending on a review, identify what the existing tests and discussion leave unanswered, whose decision the answer would help, and whether the check is worth its cost. Quota Karma [checks this assessment before each arc9 attempt](SPEC.md#marginal-review-value). If no candidate adds enough value, stop. The agent must judge the evidence; the program checks completeness and freshness.

In [shihchengwei-lab's earlier workflow](docs/statistics.md), 199 of 284 PRs (70.1%) received no public comment from the reviewer. Of the 85 that did, 64 (75.3%) had a technical finding confirmed by a fixed-version reproduction, a maintainer response or a corresponding change. These December 13, 2026 records predate Quota Karma.

## Quick Start

Paste this request into Codex. It will check for a [stable release](https://github.com/shihchengwei-lab/quota-karma/releases/latest) before installing anything.

> Read the README at `https://github.com/shihchengwei-lab/quota-karma` and help me install the latest stable GitHub Release. If none is available, stop. Reuse my existing tools and ask before installing anything. Show me where to open my private workspace.

Open the **private workspace** in Codex for everyday use. Ask it to find a PR, or give it a link. Check the proposed scope and cost before approving a review.

[Setup and updates](docs/setup.md) · [Troubleshooting](docs/setup.md#troubleshooting-and-recovery) · [Requirements and costs](#requirements--costs)

## Contribution Planning

Before taking on another review, ask Codex in your private workspace.

> What do I owe people across projects? Check my existing reviews and these issue links. What should I follow up on first, and what can wait?

Suppose you’re waiting for replies on two PRs you reviewed and one you submitted to the same project. Add your own PR to the [private commitments list](scripts/planning.md#plan-the-next-step-offline). In [v0.2.1](docs/setup.md#user-requested-update), planning, screening and starting a review all count three. That pauses automatic selection in this project. A direct PR link gets a warning at the limit.

Refresh the list with Codex before planning. The offline `plan` command can suggest a smaller check or flag a follow-up without contacting GitHub or calling a model. Archived comments remain visible for context and take no waiting slots. Without a list, screening and startup use only the review ledger and warn you about the missing context.

You can set a [demand window](scripts/planning.md#current-issue-demand) for older issues. A feature may still be missing years after people stopped asking for it. Check who still needs the change before investing time in a fix.

Ask for the next contribution and Codex will explore both issues you could fix and PRs you could review. It [ranks each group separately](scripts/ranking.md#compare-a-shortlist) and explains the tradeoff between the finalists. Specify an activity to narrow the search. For a proposed contribution, it checks how often outside contributors hear back. For a review, it checks how often the PR author replies to feedback. You can start without personal history or custom preferences. Fetching a missing sample uses GitHub CLI and spends no arc9 calls.

## What Can I Ask?

| You say | What happens |
| --- | --- |
| “Find a PR worth reviewing.” | Codex explains the first suitable candidate and asks before starting. |
| “Have we reviewed this PR already?” | [Check the ledger before opening the diff](scripts/discovery.md#before-reading-diffs). Compare revisions and discussion to see what needs another look. |
| “I use this project every day. Can I help review a PR with AI?” | Share the project link. Codex checks the rules for private AI-assisted review and public comments separately before suggesting a PR. |
| “Review this PR.” | Supply a link. Codex checks the project rules, prior discussion and review cost. |
| “Show me the smallest example that fails.” | Compare the same input before and after the change and explain the expected result. |
| “Is this another problem or better evidence for the same one?” | Codex compares the cause and the fix. [Linked revisions](scripts/findings.md#finding-revisions) count once and keep each version of the evidence. |
| “What would prove this finding wrong?” | Codex looks for a missing assumption, a counterexample or a test that could rule it out. |
| “Keep this finding private.” | Save the evidence in your workspace without drafting or posting a comment. |
| “I posted it myself. Close the review.” | Codex verifies your message on GitHub and archives the review once no work remains. |
| “Has anyone replied?” | Check the relevant discussions and identify who needs to act next. |
| “Did the author use our suggestion?” | Check the [evidence for adoption](docs/statistics.md#counting-rules). Reproducing the problem alone earns no preference for future work. |

## How It Works

```text
Choose one PR → Approve scope and cost → Independent review → Verify the evidence
                                                               ├─ Keep it private
                                                               └─ Review a draft → Approve or decline
```

The tools pin the two revisions, count attempts and check that a reproduction matches the report. In its [first report](scripts/findings.md#first-report), Codex explains who can encounter the problem, what the PR changed or promised, and whether sharing the evidence would help. Before drafting, it identifies the reader, the decision and the next step. You decide whether to post.

A finding can stay private even after you confirm it. You can [combine several findings in one comment](scripts/findings.md#findings-and-comments) on the same PR. Codex reruns each example separately. You approve the exact message and destination once. Changing any included finding requires fresh approval. If delivery is uncertain, it checks GitHub before any further action.

## Responsible Reviewing

**What could the author do with your comment?** If you can answer your question by running one more test, run it first. If an existing report already covers the problem and you have no new evidence, leave it there.

**AI can exaggerate impact.** A test can prove that an input fails without telling you how often people encounter it. Ask who can trigger the problem, what they would observe and what the author could usefully change.

Follow each project's AI and contribution rules, including restrictions on drafting. Read and understand anything you send. For a possible security concern, keep details out of public discussion and use the affected project's official private reporting channel.

## Real-World Results

[Explore selected public reviews](https://shihchengwei-lab.github.io/portfolio/#cases) to see the original discussions. [Counting rules and limitations](docs/statistics.md) explain how technical confirmation, author action and a verified fix differ.

## Requirements & Costs

- Use Python 3.11 or newer, Git, signed-in Codex and GitHub command-line tools, the arc9 skill and a running Docker engine. Ask Codex to check these for you.
- The setup check makes no model call. A review uses your Codex quota. You approve an arc9 call limit for one PR. A timed-out attempt counts. The limit does not cap total Codex usage.
- The default arc9 deadline is 15 minutes per attempt. You can request a different deadline. There is no automatic retry.
- Building and testing a project can consume bandwidth, disk space, CPU and memory. Check the estimate before a large download or build.
- Windows, Ubuntu and macOS passed the offline tests. During v0.1.0 validation, live arc9 reviews passed on Windows and in Ubuntu under WSL using Windows Codex. See [platform checks and limitations](docs/release.md).

## Make It Yours

As of December 20, 2026, I’ve chosen to exclude Anthropic’s official repositories from Quota Karma’s [default contribution suggestions](SPEC.md#defaults-and-overrides). [Why?](https://www.anthropic.com/news/expanding-safeguards-ai-research) I disagree with Anthropic’s decision to block LLM pretraining research starting with its next Opus model. You can choose differently in your own workspace.

Tell Codex what you prefer, such as “Favor documentation tools and projects I haven't reviewed recently.” Save ongoing preferences in your private workspace's `strategy.md`.

Start with [general discovery](strategies/default.md) or compare up to three candidates using the [high-leverage strategy](strategies/high-leverage.md). A direct PR link skips discovery preferences. Project rules and approval requirements still apply.

[Current specification](SPEC.md) · [Product principles](PRINCIPLES.md) · [Review workflow](WORKFLOW.md) · [Workspace design](docs/architecture.md) · [Contributing](CONTRIBUTING.md) · [Private reporting](SECURITY.md)

## Powered by arc9

[arc9](https://github.com/shihchengwei-lab/arc-9) is a required, separately installed review skill. It receives the scoped change and relevant code without earlier review opinions. Quota Karma reads arc9's model, reasoning effort and service tier before asking you to approve the work.

## License

[MIT](LICENSE) © 2026 [shihchengwei-lab](https://github.com/shihchengwei-lab)

*The best code is the code you don’t have to write. The best comment is the one you don’t have to leave.*
