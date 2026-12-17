# Daily research visibility and manual publishing runbook

## Daily automation

1. GitHub Actions runs daily at 10:07 AM IST, or can be started manually.
2. It discovers non-archived, non-fork public repositories for the configured owner.
3. Public evidence collection reads repository metadata, languages, README context, up to three recent commits, changed paths, aggregate diff statistics, and available textual patch excerpts.
4. It creates six PDFs: one master report and one platform-specific draft each for LinkedIn, X, Instagram, DEV/Hashnode, and Threads.
5. It uploads the PDFs as the `daily-research-visibility-pdfs` artifact, retained for 30 days.
6. It creates or updates the daily GitHub review issue with a per-platform manual approval checklist.

Public repository reads are unauthenticated. The GitHub Actions token is used only to create or update issues in this central repository. Private repositories are not scanned.

## Approval process — manual only

1. Open the daily review issue linked in the workflow logs.
2. Download the artifact from that same workflow run.
3. Open each source commit and inspect the relevant changed files.
4. Verify the problem statement, design rationale, alternatives, tests, benchmarks, and outcomes from first-hand knowledge.
5. In the issue, check only the platform drafts you have reviewed and approved.
6. Publish manually on the destination platform when ready.

**Approval checkboxes are a review record only. They do not trigger publishing or scheduling.** This repository contains no social publishing credentials or automatic posting integration. No action in this workflow sends content externally.

## Research and editorial quality gate

- A commit message, filename, changed-line count, or diff excerpt is not proof of correctness or impact.
- GitHub may omit textual patches for large or binary files. Open the commit directly when a patch is unavailable.
- Do not claim tests, benchmarks, deployment, adoption, or business outcomes unless independently verified.
- Explain the engineering problem, constraints, intended contract, trade-offs, and validation only when supported by source evidence or author knowledge.
- Remove confidential, customer, employer, and security-sensitive information.
- Treat all generated text as an editorial draft, not an independently verified technical article.

## Initial publishing-time experiments (IST)

| Platform | Days | Starting time | Experiment |
|---|---|---:|---|
| LinkedIn | Tue–Thu | 4:00 PM | Compare midweek research posts |
| X | Tue–Thu | 8:30 PM | Compare evening with one weekday morning slot |
| Instagram | Thu, Sat | 7:30 PM | Use carousel insights and follower active-time data |
| DEV / Hashnode | Tue, Wed | 4:00 PM | Measure reads and meaningful technical responses |
| Threads | Thu, Sun | 8:30 PM | Compare with weekday morning |

These are broad benchmark hypotheses, not account-specific truths. Avoid publishing the same item everywhere on the same day. Select the strongest research signal and adapt it to each platform.

## Weekly learning loop

Every week, review published posts at consistent ages (for example, 7 and 28 days). Record the post URL, platform, topic, format, exact publish time in IST, reach/impressions, replies, shares, saves, link clicks, and GitHub traffic where available.

Use `templates/post-performance-log.csv` as the tracking template. Use native platform analytics as the primary source. Compare each platform against its own baseline rather than comparing raw numbers across platforms.

At the end of 4–6 weeks:
- Identify which research themes attract substantive technical discussion.
- Compare formats within each platform.
- Compare time slots using posts of similar age and format.
- Keep successful topic/format combinations; stop repeating weak ones.
- Update the timing hypotheses from actual account data.

## Safety

**This workflow generates research reports and review material only. It never publishes, schedules, or sends content.** Social account connections are not required.
