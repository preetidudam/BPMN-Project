# BPMN Extraction Benchmark

Offline, reproducible benchmark for comparing extractors (current AI pipeline, demo fallback,
and the future independent engine) against manually defined gold BPMN structures.

Gold models are never taken from AI output.

## Running

From the `backend` directory:

```bash
python -m benchmark.run_benchmark --mode gold       # scorer self-test: every case must be an exact match
python -m benchmark.run_benchmark --mode demo       # existing no-API-key fallback
python -m benchmark.run_benchmark --mode recorded --recorded-dir path/to/outputs
```

Options: `--splits frozen,sample,dev` (default), `--out <dir>` (default `benchmark/results`), `--run-id <name>`.

No mode calls an external API. To benchmark another extractor, save its output for each case as
`<recorded-dir>/<case_id>.json` (a `BPMNModelResponse` JSON object, or `{"model": {...}}`) and use `recorded` mode.

Each run writes `run.json` (git commit, dirty flag, versions, SHA-256 of every case file),
`cases/<id>.json`, `summary.json`, `summary.md` and `rubric_sheet.csv`.

## Splits

| Folder | Split | Content | Verification |
|---|---|---|---|
| `cases/frozen_v1/` | `frozen` | TC-V1-01 to TC-V1-10, text and gold from `V1_BPMN_BENCHMARK_SPECIFICATION.md` | `spec` |
| `cases/samples/` | `sample` | The four examples in `frontend/src/samples.js` | `draft` |
| `cases/dev/` | `dev` | Development cases for building the engine | `draft` |
| `cases/heldout/` | `heldout` | Final evaluation only; see its README | written by the team |

Rules can be tuned against `frozen`, `sample` and `dev`. Never against `heldout`.

## Case format

```json
{
  "id": "DEV-03",
  "title": "...",
  "split": "dev",
  "categories": ["xor", "merge"],
  "source": "...",
  "verification": {"status": "draft", "by": null, "date": null, "notes": "..."},
  "text": "The process description given to the extractor.",
  "expects_model": true,
  "model": { "tasks": [...], "events": [...], "gateways": [...], "sequence_flows": [...] },
  "task_meta": {"T1": {"aliases": ["Other acceptable names"], "actors": ["Canonical Actor", "Accepted Alias"]}},
  "label_aliases": {"Approved": ["Yes"]},
  "notes": "Judgement calls a reviewer should check."
}
```

- `model` uses the existing `BPMNModelResponse` schema. Task IDs are stable keys (`T1`, `T2`, ...).
- One canonical model is enough: equivalent variants (an optional merge gateway, one or several
  end events, different IDs) score identically because comparison is behavioural.
- Clarification cases set `"expects_model": false` and list `expected_ambiguities` instead of a model.

## Scoring (`compare.py`)

1. **Task matching**: predicted tasks are matched one-to-one to gold tasks by stemmed word overlap
   with the gold name or an alias (Dice >= 0.5); the actor breaks ties.
2. **Traces**: both models are executed with the semantic validator's token-game simulation
   (loops unrolled once, all parallel interleavings) and their task traces are compared.
3. **Behavioural profile**: for every pair of gold tasks the relation (before, after, concurrent,
   mutually exclusive) is compared.
4. **Critical errors** (V1 spec Part 8): concurrency serialization, mutual exclusion inversion,
   loop erasure, premature activation, deadlock, XML failure (fatal); omitted phase, actor erasure,
   missing exit path, unconditional gateways, hallucinated loops or parallelism (major).

The A-J rubric in `rubric_sheet.csv` is completed by a human reviewer. Automatic metrics are evidence, not grades.

## Verifying a draft case

1. Read the text and check every task, actor, gateway, condition and flow in `model` against it.
2. Check the `notes` field for judgement calls and agree on them as a team.
3. Run `python test_benchmark_harness.py`; every gold model must pass both validators and score exactly against itself.
4. Set `"verification": {"status": "verified", "by": "<name>", "date": "<YYYY-MM-DD>"}`.
