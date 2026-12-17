# Daily research visibility and manual publishing runbook

## Daily process

1. GitHub Actions runs daily at 10:07 AM IST, or can be started manually.
2. It scans eligible public repositories and gathers README, language, commit and changed-path evidence.
3. It creates six PDFs: one master report and one each for LinkedIn, X, Instagram, DEV/Hashnode and Threads.
4. Download the daily-research-visibility-pdfs artifact from the completed workflow run. Artifacts are retained for 30 days.
5. Open source links and verify technical interpretation, context, rationale, trade-offs and validation.
6. Manually publish only content you consider accurate and worthwhile. The automation cannot publish or schedule posts.

## Initial publishing-time experiments (IST)

| Platform | Days | Starting time | Experiment |
|---|---|---:|---|
| LinkedIn | Tue–Thu | 4:00 PM | Research posts; compare Wednesday 4 PM with other midweek slots |
| X | Tue–Thu | 8:30 PM | Compare evening with one weekday morning slot |
| Instagram | Thu, Sat | 7:30 PM | Carousel posts; inspect follower active-time insights |
| DEV / Hashnode | Tue, Wed | 4:00 PM | Long-form technical article; measure reads and meaningful responses |
| Threads | Thu, Sun | 8:30 PM | Research notes; compare with weekday morning |

These are starting hypotheses from broad 2026 timing research. They are not guaranteed best times for this account. Avoid publishing the same item on every platform at once; stagger adaptations over several days.

## Measurement plan

Run a 4–6 week experiment. For every manually published post, record platform/account, exact publish date/time in IST, post URL and content version, format/topic, impressions or reach, engagements, replies, saves/shares, link clicks and GitHub traffic where available. Compare posts at the same age (for example, 7 and 28 days) and compare each platform with its own baseline.

Use native account analytics as the primary source. Instagram Professional Dashboard provides audience activity and post-level insights. Buffer or Metricool are optional cross-platform reporting tools; neither is required to generate or publish these PDFs.

## Quality and safety gate

- A commit message is not proof of implementation quality or impact.
- Do not claim tests, benchmarks, deployment or business outcomes unless verified.
- Remove confidential, employer, customer and security-sensitive details.
- Treat all generated content as a draft requiring human fact-checking.
- No social credentials, automatic publishing or scheduling are part of this repository.
