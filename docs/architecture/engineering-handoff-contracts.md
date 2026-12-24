# Versioned engineering hand-offs

## Purpose

The orchestration layer needs a stable way to pass evidence and proposals between scheduled or manually invoked stages. A hand-off is a persisted data contract. It is not an instruction to execute arbitrary work and does not grant authority.

## Contract

`engineering_handoff.v1` remains unchanged and immutable in `schemas/engineering_handoff.schema.json`. This stage integration uses `engineering_handoff.v2`, defined in `schemas/engineering_handoff_v2.schema.json`. Both are registered in `contracts/registry.json`.

Each hand-off carries:
- stable hand-off, correlation, and idempotency identifiers, plus an attempt number and optional link to the previous failed attempt;
- producer and consumer stage identifiers;
- type, timestamps, expiry, and lifecycle status;
- an authority ceiling limited to observation, analysis, or proposal;
- evidence identifiers and a payload reference;
- a normalized relative payload path, required payload SHA-256 digest, source-state Git revision, and policy reference.

## Authority boundary

A consumer must treat the payload as untrusted data and independently validate its schema, expected producer, provenance, expiry, payload digest, evidence references, and policy. Lifecycle transitions use an expected-current-status check. Failed hand-offs are terminal; retries create a new record linked to the failed attempt and must preserve the same source revision, payload digest, and evidence set. Completed records carry a completion timestamp. The contract never grants execution authority above L2. `approval_required` is a gate signal for a separately controlled operation; routine evidence and analysis hand-offs may be consumed without human approval. Human approval remains mandatory for experiments, decisions, and exact consequential actions. It does not implement GDI policy or replace a future exact-action approval protocol.

## Compatibility and activation

`engineering_handoff.v1` is already active and remains unchanged. The v2 contract is activated together with its producer and consumer stages, validation tests, and private-state persistence path. New required fields and retry lineage belong in v2; they are not back-ported into v1. Once activated, each version is immutable except for compatible optional additions; a breaking change requires a new contract identifier/version. Unknown identifiers or versions must fail closed.

## Stage integration

The scheduled ingestion stage emits an evidence hand-off for engineering analysis. Analysis validates the hand-off, verifies the payload digest and evidence lineage, then emits an analysis hand-off for knowledge generation. Knowledge generation validates that hand-off before consuming the engineering-change snapshot. Hand-offs are persisted under the private state repository's `data/ingestion/operations/handoffs/` path and travel only inside the encrypted state artifact. A hand-off is tied to the source-state Git revision and payload digest; correlation and idempotency identifiers make retries of the same workflow run stable.

## Current limitation

This does not implement a central state writer, durable delivery queue, cross-repository dispatch, or exactly-once processing. GitHub Actions concurrency is not treated as a durable queue. The GDI enforcement integration remains pending authoritative governance material.
