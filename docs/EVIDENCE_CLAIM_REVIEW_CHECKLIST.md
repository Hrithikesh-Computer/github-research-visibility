# Evidence claim review checklist

Use this checklist when adding or materially changing a project claim in the public registry, README, portfolio draft, or evidence ledger.

## Claim quality

- [ ] The claim describes one observable capability or bounded result.
- [ ] The claim names the relevant implementation boundary.
- [ ] The claim distinguishes local tests, repeatable evidence, non-production validation, and production operation.
- [ ] The claim does not turn a design proposal, mock, offline fixture, or CI configuration into a deployment claim.
- [ ] Quantitative claims identify the measurement method, environment, sample, and date.
- [ ] Limitations and unverified cases are stated next to the claim.

## Evidence quality

- [ ] The evidence link resolves to the exact source, test, workflow, artifact, or decision.
- [ ] Tests actually exercise the behavior described by the claim.
- [ ] Negative cases and failure behavior are represented where relevant.
- [ ] Hosted CI claims link to a specific successful run, not only a workflow badge.
- [ ] The evidence maturity level is justified by the evidence, not by repository activity or file count.
- [ ] The evidence ledger's last-verified date reflects an actual review.

## Review and publication

- [ ] A reviewer who did not author the claim can reproduce or inspect the evidence.
- [ ] The reviewer records what was checked and what remains unverified.
- [ ] The registry summary and portfolio wording preserve the same scope and limitations.
- [ ] No private source, credentials, customer data, or operational state is included.
- [ ] Generated public content remains a draft until the exact revision is explicitly approved.

## Decision

Record one outcome: **accepted**, **accepted with narrower wording**, **needs more evidence**, or **rejected**. Do not silently upgrade maturity or rewrite verification dates to make a claim appear current.
