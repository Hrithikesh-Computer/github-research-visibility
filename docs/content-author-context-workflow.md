# Editorial author-context workflow

The content generator is intentionally evidence-led. GitHub events can establish what changed, but they usually cannot establish why a decision was made, what alternatives were considered, whether a test was actually run, or what operational outcome followed.

Use this workflow to turn a source-linked draft into a useful technical portfolio piece without filling those gaps with invented detail.

## 1. Select one source change

Prefer a change with a concrete engineering problem, implementation boundary, and verifiable source files. Avoid turning routine maintenance into a case study. Keep the generated asset in `draft` state throughout this process.

## 2. Complete the author brief

Copy [the author-context brief](../templates/content-author-context.md) for the selected asset. Answer only what you can personally verify. Mark unavailable details as `Unknown`; do not infer them from commit messages or filenames.

Useful context includes:
- the problem or constraint that prompted the work;
- the system boundary and relevant architecture;
- the alternatives considered and the reason for the chosen approach;
- implementation details not obvious from the diff;
- tests actually run, with commands and outcomes;
- observed results, including limitations and regressions;
- what you would change with hindsight.

Do not include secrets, customer data, internal URLs, private repository names, or confidential architecture.

## 3. Reconcile every factual statement

Classify statements in the draft and author brief:

| Class | Treatment |
| --- | --- |
| Source-observed | Keep with a source link and precise wording. |
| Author-confirmed | Keep only when the author can personally verify it; label it as author context where useful. |
| Measured outcome | Include the measurement, method, environment, and date. |
| Unknown / unverified | Omit, or explicitly state that it was not measured or verified. |

A test file is evidence that a test exists, not that it ran or passed. A workflow definition is evidence of configured automation, not evidence of a successful run. A code change is not proof of production impact.

## 4. Rewrite for engineering value

Use this sequence for a technical note or article:

1. **Problem:** the concrete constraint, failure mode, or engineering need.
2. **Context:** only the system details needed to understand the problem.
3. **Decision:** what was changed and why; include alternatives only if confirmed.
4. **Implementation:** the important mechanics and boundaries.
5. **Validation:** exact tests or checks actually executed; otherwise state the gap.
6. **Trade-offs:** known limitations, risks, and what remains unresolved.
7. **Evidence:** links to the relevant commit, files, tests, and workflow runs.

Adapt the same verified story for social formats. Do not manufacture dramatic hooks, metrics, or claims to make a short post more engaging.

## Editorial voice

Use the canonical portfolio voice: precise, measured, useful, and accountable. Open with the concrete problem or observed change rather than a hype hook. Prefer direct sentences and specific language. Avoid unsupported superlatives and phrases such as "revolutionary", "game-changing", "cutting-edge", "seamless", "world-class", and "best-in-class". Do not label a prototype production-ready or imply that an unverified integration is live. Use a specific next action such as "View project", "Read the evidence", or "View source".

This voice guidance never overrides evidence rules: a polished sentence must not strengthen a claim beyond its source.

## 5. Quality gate before review

- [ ] The problem statement is author-confirmed or clearly framed as an observed change, not assumed motivation.
- [ ] Every technical claim has source evidence or explicit author confirmation.
- [ ] Tests are described only when their execution and outcome are known.
- [ ] No performance, reliability, security, or business impact is claimed without measurement.
- [ ] Limitations and unknowns are visible.
- [ ] The content is understandable without reading the entire diff.
- [ ] Private or sensitive details have been removed.
- [ ] The exact asset revision and evidence links are preserved.

## 6. Keep approval separate

Completing an author brief does not approve an asset. Editing content changes its revision and must invalidate any approval tied to an earlier revision. Use the repository's exact-revision human review workflow only after the final content and evidence have been checked. Publishing remains a separate, explicit action.

## Current limitation

This brief is a human-in-the-loop authoring aid. It does not automatically merge answers into generated assets, change approval records, or publish content. Keep the completed brief with your private working notes until a reviewed integration path exists.
