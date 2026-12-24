# Versioned engineering hand-offs

## Purpose

The orchestration layer needs a stable way to pass evidence and proposals between scheduled or manually invoked stages. A hand-off is a persisted data contract. It is not an instruction to execute arbitrary work and does not grant authority.

## Contract

The first contract is `engineering_handoff.v1`, defined in `schemas/engineering_handoff.schema.json`. The registry is `contracts/registry.json`.

Each hand-off carries:
- stable hand-off, correlation, and idempotency identifiers;
- producer and consumer stage identifiers;
- type, timestamps, expiry, and lifecycle status;
- an authority ceiling limited to observation, analysis, or proposal;
- evidence identifiers and a payload reference;
- an optional payload digest and policy reference.

## Authority boundary

A consumer must treat the payload as untrusted data and independently validate its schema, provenance, expiry, and policy. The contract never grants execution authority above L2. `approval_required` is a gate signal for a separately controlled operation; routine evidence and analysis hand-offs may be consumed without human approval. Human approval remains mandatory for experiments, decisions, and exact consequential actions. It does not implement GDI policy or replace a future exact-action approval protocol.

## Compatibility and activation

The hand-off contract remains `proposed` until its producer and consumer stages, validation tests, and private-state persistence path are merged together. Pre-activation schema tightening is permitted because no v1 hand-offs are yet in service. Once activated, v1 is immutable except for compatible optional additions; a breaking change requires a new contract identifier/version. Unknown identifiers or versions must fail closed.

## Current limitation

This establishes the contract boundary only. It does not yet implement a central state writer, durable delivery queue, cross-workflow dispatch, or exactly-once processing. GitHub Actions concurrency is not treated as a durable queue. The GDI enforcement integration remains pending authoritative governance material.
