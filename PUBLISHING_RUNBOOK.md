# Publishing and approval runbook

This repository generates a research review packet. It is deliberately not a publishing service. The weekly GitHub Actions workflow has no social credentials and cannot publish or schedule content.

## Weekly operating cycle

1. **Generate:** GitHub Actions runs Monday at 10:07 IST, or a maintainer starts it manually.
2. **Inspect:** Open the weekly issue and follow its README, commit, changed-path, and diff links.
3. **Fact-check:** Confirm the problem, technical mechanism, trade-offs, tests, and outcomes against the source. The generator does not run tests or infer production impact.
4. **Edit per channel:** Do not copy one identical post everywhere. Keep LinkedIn explanatory, X concise and threaded, Instagram visual and carousel-led, Threads conversational, and DEV/Hashnode long-form and technically complete.
5. **Approve explicitly:** Approve each platform's final text and destination separately. GitHub issue checkboxes are editorial tracking only; they do not authorize or trigger publication.
6. **Publish separately:** Use an authorized publishing integration only after the exact final draft and destination have been shown to the author and the author explicitly approves that version.
7. **Record:** Add the final post URL and publication date to the issue. Record performance metrics at a consistent age (for example, 7 days and 28 days).

## Platform coverage

| Platform | Current path | Notes |
|---|---|---|
| LinkedIn | Prepare draft; publish through an authorized provider or manually | The current vidIQ social connection flow does not offer a new LinkedIn OAuth connection. |
| X | vidIQ social publishing after account connection | Re-check character limits, links, and account permissions. |
| Instagram | vidIQ social publishing after account connection | Carousel artwork must be prepared as media assets; text alone is not a carousel. |
| Threads | vidIQ social publishing after account connection | Review the platform-specific copy and media. |
| DEV / Hashnode | Prepare article in Markdown; publish manually in the platform editor | No connected DEV/Hashnode publishing integration is configured in this project. |

## Non-negotiable approval gate

- A checkbox, prior approval of a different draft, or a request to build the system is **not** approval to publish.
- Approval must identify the exact platform, account/destination, content version, media, and timing.
- If any of those change after approval, show the revised draft and obtain approval again.
- Never publish employer, customer, confidential, security-sensitive, or private-repository information.
- Never claim a test, benchmark, deployment, or business outcome unless there is direct evidence and the author confirms it.

## Current connection status

Social accounts are not considered connected until the provider's authorization flow has been completed and the account is confirmed by a fresh account-list check. Never store passwords, OAuth links, or social tokens in this repository or a GitHub issue.

## Performance review

For each published item, record:
- platform, account, URL, publish timestamp, and content version;
- impressions/reach, engagements, comments, saves/shares, link clicks where available;
- GitHub profile/repository traffic changes where available;
- 7-day and 28-day results, with platform definitions kept separate.

Compare posts against the account's own baseline. Do not compare raw impressions across platforms as if they were equivalent.
