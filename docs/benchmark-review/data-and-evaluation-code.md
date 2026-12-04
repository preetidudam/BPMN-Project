# Benchmark Data and Evaluation Code

The P1 benchmark has two parts that are reviewed, versioned and frozen separately. Neither is
committed yet.

## Benchmark data

**What it is:** the cases themselves: process description text, gold BPMN model, accepted task
and actor aliases, expected P1 status, expected ambiguity types and notes.

**Where it lives:** `backend/benchmark/cases/`

| Folder | Content |
|---|---|
| `frozen_v1/` | TC-V1-01 to TC-V1-10, taken from `V1_BPMN_BENCHMARK_SPECIFICATION.md` |
| `samples/` | The four examples from `frontend/src/samples.js` |
| `dev/` | Development cases (DEV-, DEV-C-, DEV-P-) |
| `heldout/` | Only a README; held-out cases are kept outside the shared workspace |

**Who changes it:** the review team, through `reviews.csv`, `resolutions.csv` and `revisions.csv`.

**How it is frozen:** `git-freeze-instructions.md` (case folder only), identified by the
normalized fingerprint and the Git tree ID.

**What a change means:** a different benchmark version. After the freeze, any change needs a
new version with a changelog entry and a new fingerprint.

## Benchmark evaluation code

**What it is:** the code that loads the cases, runs an extractor, and scores the result.

| File | Role |
|---|---|
| `backend/benchmark/gold_schema.py` | Case format, validation, scope and expected-status rules |
| `backend/benchmark/compare.py` | Scoring of a produced model against a gold model |
| `backend/benchmark/engine_eval.py` | Engine metrics by verification status and scope |
| `backend/benchmark/run_benchmark.py` | Runner (`gold`, `demo`, `recorded`, `engine` modes) |
| `backend/semantic_validator.py` | Behavioural checks used by the scorer |
| `backend/test_benchmark_harness.py`, `backend/test_engine_benchmark.py` | Tests of the evaluation code |

**Who changes it:** developers, through the normal approval process for code changes.

**What a change means:** the same data may score differently. A reported score is therefore
only meaningful together with the data version **and** the evaluation code version used.

## Why the separation matters

- **Reproducing a score** needs both versions. Record both with every reported result.
- **Freezing the data does not freeze the scoring.** For example, the proposed "decision
  erased" critical error would change scores on the same data.
- **Gold-model reviewers judge only the data.** Evaluation code changes are reviewed as code.
- **The engine is neither.** `backend/engine/` is the system being evaluated; it never
  defines what is correct.

## Current state

| Part | Committed | Notes |
|---|---|---|
| Benchmark data (76 cases) | No | Raw fingerprint `0f4cc60ae6c9f44dbe31cd9fbbbf107aa582ffc2bd8a55c03bcdc8396bd480ae`; normalized fingerprint `d8c65884f87d0f71efe3728293d044bf17133d2239b3c969454d259be0e5cb0d` |
| Evaluation code | No | Depends on the uncommitted `semantic_validator.py`; how to version it is decision D11 |
| Engine | No | Not part of the benchmark |
