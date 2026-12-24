# Deterministic decision support

## Purpose

Provide a repeatable comparison of human-authored engineering alternatives. The evaluator ranks options and returns five useful decision lenses. It does not make the decision, approve an experiment, authorize an action, or publish anything.

## Input

A decision input must include at least two options. Each option carries:
- a stable option ID, name and summary;
- one or more evidence IDs;
- six ratings on a 0–5 scale: feasibility, reliability, evidence strength, cost efficiency, adaptability and experimentation value.

A rating of 5 is favourable. In particular, a higher cost-efficiency score means lower expected cost and effort. Ratings are supplied by a human or an evidence-appraisal process; the evaluator does not verify the evidence behind them.

## Overall score

The weighted multi-criteria score is:

| Criterion | Weight |
|---|---:|
| Feasibility | 25% |
| Reliability | 25% |
| Evidence strength | 20% |
| Cost efficiency | 15% |
| Adaptability | 15% |

Experimentation value is kept separate from the overall score so that an experimental option is not automatically rewarded as the best operational choice.

## Five selections

The output identifies:
1. Best overall — highest weighted score.
2. Lowest risk — highest reliability, with overall score as a tie-breaker.
3. Lowest cost — highest cost-efficiency rating, with overall score as a tie-breaker.
4. Most adaptable — highest adaptability rating, with overall score as a tie-breaker.
5. Most experimental — highest experimentation value, then evidence strength and reliability.

Selections may overlap. Ties are resolved deterministically using evidence strength and then the stable option ID. This makes repeated evaluations reproducible.

## Authority and limitations

- The output is `proposal_only` with an L2 proposal ceiling.
- The decision owner is always human.
- Scores are comparative ratings, not probabilities, guarantees or objective truth.
- The evaluator does not infer missing evidence or invent ratings.
- It does not approve experiments, accept decisions on behalf of the owner, or execute repository changes.
- Quantum-inspired exploration is not included. No quantum advantage is claimed.

## Run

```bash
python scripts/evaluate_decision_options.py --input decision-input.json --evidence-jsonl data/ingestion/evidence.jsonl --output decision-evaluation.json
```

The evaluation stores a SHA-256 digest of the canonical input and a stable evaluation ID. The input file remains the source of truth for the assumptions and ratings. When an evidence JSONL file is available, pass it with `--evidence-jsonl` to verify that every referenced evidence ID exists in that ledger. This checks reference existence, not source quality or claim correctness.
