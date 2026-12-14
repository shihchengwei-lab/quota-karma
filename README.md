![Quota Karma — Turn leftover tokens into good karma. A traveler repairs a bridge as flowers bloom behind them.](assets/banner.png)

# Quota Karma

Got AI quota left over, or a reset voucher about to expire? Pick an open-source project you use and help its maintainers check a pull request (PR).

Quota Karma guides Codex through one review at a time. It finds a change worth checking, gets an independent review from [arc9](https://github.com/shihchengwei-lab/arc-9), then helps you reproduce the result and decide whether to comment.

**Your AI quota may go unused. A maintainer's time never does.**

In [shihchengwei-lab's earlier workflow](docs/statistics.md), 199 of 284 PRs (70.1%) received no public comment from the reviewer. Of the 85 that did, 64 (75.3%) had a technical finding confirmed by a fixed-version reproduction, a maintainer response or a corresponding change. These December 13, 2026 records predate Quota Karma.

## Quick Start

**Pre-release.** There is no stable release yet. If you already have a development checkout, open it in Codex and use this prompt.

> Read docs/setup.md in Quota Karma. Use this development checkout. Check my existing tools, ask before installing anything, and create a separate private workspace. Tell me which folder to open. Don't start a review.

After the first stable release, you can start with the repository URL instead.

> Read the README at `https://github.com/shihchengwei-lab/quota-karma` and help me install the latest stable GitHub Release. If none is available, stop. Reuse my existing tools and ask before installing anything. Show me where to open my private workspace.

Open the **private workspace** in Codex for everyday use. Ask it to find a PR, or give it a link. Check the proposed scope and cost before approving a review.

[Setup and updates](docs/setup.md) · [Troubleshooting](docs/setup.md#troubleshooting-and-recovery) · [Requirements and costs](#requirements--costs)

## What Can I Ask?

| You say | What happens |
| --- | --- |
| “I use DuckDB every day. Find a PR I could help with.” | Codex looks for an eligible change and explains what you could check. |
| “Review this PR.” | Supply a link. Codex checks the project rules, prior discussion and review cost. |
| “Show me the smallest example that fails.” | Compare the same input before and after the change and explain the expected result. |
| “I posted it myself. Close the review.” | Codex verifies your message on GitHub and archives the review once no work remains. |
| “Has anyone replied?” | Check the relevant discussions and identify who needs to act next. |

## How It Works

```text
Choose one PR → Approve scope and cost → Independent review → Verify the evidence
                                                               ├─ Keep it private
                                                               └─ Review a draft → Approve or decline
```

The tools pin the two revisions, count attempts and check that a reproduction matches the report. Codex interprets the project's promises, looks for contrary evidence and checks whether someone already raised the issue. You decide whether the result deserves the author's time.

A finding can stay private even after you confirm it. If you want Codex to post, it needs separate approval for the exact text and destination. If delivery is uncertain, it checks GitHub before any further action.

## Responsible Reviewing

**AI can exaggerate impact.** A test can prove that an input fails without telling you how often people encounter it. Ask who can trigger the problem, what they would observe and what the author could usefully change.

Follow each project's AI and contribution rules, including restrictions on drafting. Read and understand anything you send. For a possible security concern, keep details out of public discussion and use the affected project's official private reporting channel.

## Real-World Results

[Explore selected public reviews](https://shihchengwei-lab.github.io/#cases) to see the original discussions. [Counting rules and limitations](docs/statistics.md) explain how technical confirmation, author action and a verified fix differ.

## Requirements & Costs

- Use Python 3.11 or newer, Git, signed-in Codex and GitHub command-line tools, the arc9 skill and a running Docker engine. Ask Codex to check these for you.
- The setup check makes no model call. A review uses your Codex quota. You approve an arc9 call limit for one PR. A timed-out attempt counts. The limit does not cap total Codex usage.
- The default arc9 deadline is 15 minutes per attempt. You can request a different deadline. There is no automatic retry.
- Building and testing a project can consume bandwidth, disk space, CPU and memory. Check the estimate before a large download or build.
- The offline tests have run on Windows and Ubuntu under WSL. Clean installation and live review checks are tracked [separately](docs/release.md).

## Make It Yours

Tell Codex what you prefer, such as “Favor documentation tools and projects I haven't reviewed recently.” Save ongoing preferences in your private workspace's `strategy.md`.

Start with [general discovery](strategies/default.md) or compare up to three candidates using the [high-leverage strategy](strategies/high-leverage.md). A direct PR link skips discovery preferences. Project rules and approval requirements still apply.

[Review workflow](WORKFLOW.md) · [Workspace design](docs/architecture.md) · [Contributing](CONTRIBUTING.md) · [Private reporting](SECURITY.md)

## Powered by arc9

[arc9](https://github.com/shihchengwei-lab/arc-9) is a required, separately installed review skill. It receives the scoped change and relevant code without earlier review opinions. Quota Karma reads arc9's model, reasoning effort and service tier before asking you to approve the work.

## License

[MIT](LICENSE) © 2026 [shihchengwei-lab](https://github.com/shihchengwei-lab)

*No guarantees that your next build will pass. But it can't hurt.*
