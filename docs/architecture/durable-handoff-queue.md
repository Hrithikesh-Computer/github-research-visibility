# Durable hand-off queue

## Why

GitHub Actions concurrency groups are not durable queues. A concurrency group permits one running and one pending run; a newer pending run can replace an older pending run. The platform therefore must not be treated as the record of work waiting to be processed.

## Queue model

The private state repository's data/ingestion/operations/handoffs/ directory is the durable work ledger. Each hand-off is a separate versioned JSON record. Records are selected FIFO by creation time, then attempt number and stable hand-off ID.

- proposed: eligible for consumption.
- accepted: claimed by the consumer in its working snapshot.
- completed: successfully consumed and persisted with the consumer's output.
- failed, rejected, cancelled, expired: terminal; never silently retried.

A consumer selects the oldest pending item with validate-next. It validates the schema, trusted producer, expected consumer and payload, expiry, digest, evidence references and authority ceiling. It then transitions proposed -> accepted, processes the input, and transitions accepted -> completed. The state snapshot and completion transition are committed together. If the run fails before persistence, the durable state still contains the original proposed record, so a later scheduled run can retry it. Explicit retries create a new hand-off linked to the failed record.

## Delivery semantics

This is at-least-once processing with idempotent hand-off identity and a durable completion ledger. It is not exactly-once execution. A consumer must make its output idempotent and preserve source revision and payload digest. Optimistic base-revision checks prevent a stale snapshot from overwriting newer private state.

A failed record is not automatically retried forever. Retry creation is explicit and bounded by the hand-off attempt lineage and expiry. Unknown, malformed or approval-gated work fails closed.

## Scheduling

Ingestion remains scheduled every six hours. Analysis and knowledge stages are staggered after ingestion and process the oldest outstanding hand-off. If a scheduled invocation is skipped or a concurrency pending slot is replaced, the hand-off remains in private state for a later run. Each consumer logs queue depth, status counts, and the age of the oldest non-expired pending item before processing. Queue depth and age must be monitored before claiming the pipeline is caught up.

## Limits

The queue is durable only after its producer snapshot has been persisted in the private state repository. A failed ingestion run that never persists its hand-off cannot enqueue work. The queue does not provide cross-repository transactional commits, a distributed lock, or exactly-once semantics. The single-writer concurrency and optimistic revision check remain necessary.
