# ADR 0001: Evidence-first analysis and human authority

- Status: Accepted
- Date: 2026-12-18

## Context

The platform converts repository activity into technical explanations, portfolio statements, and audiovisual content. Source code and diffs reveal only part of the engineering story. Commit messages and filenames cannot establish motivation, correctness, test execution, production impact, or business outcomes. AI-generated content can amplify unsupported assumptions.

## Decision

1. Every substantive claim links to evidence or is explicitly labelled author-confirmed, inferred, or unknown.
2. Source evidence and model interpretation are stored separately.
3. Test presence, test execution, and passing test results are distinct states.
4. Repository content is untrusted input and cannot alter agent instructions or tool permissions.
5. Analysis agents are read-only. Generators create drafts and artifacts only.
6. Approval binds to an exact asset revision and evidence set.
7. The initial product has no automatic publish, schedule, or send capability.

## Consequences

- Evidence and approval records are first-class data.
- Drafts may be incomplete where evidence is unavailable; this is preferable to fabricated detail.
- Approval must become stale when content revision or supporting evidence changes.
- The existing manual PDF workflow remains available during migration.
- Future external distribution requires a separate design and explicit user authorization.
