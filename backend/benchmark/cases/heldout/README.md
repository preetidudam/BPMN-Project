# Held-out test cases

This folder is intentionally empty of cases. It holds the final evaluation set for the independent
extraction engine and must stay separate from the development cases in `../dev/`.

Rules for this split:

1. Cases are written by a team member who does not work on the engine's extraction rules.
2. They are written and frozen **before** engine implementation (P1) starts, then not edited.
3. Use the format described in `../../README.md`, with `"split": "heldout"` and IDs `HELDOUT-01`, `HELDOUT-02`, ...
4. Cover the same categories as the dev set: sequential, multiple actors, conditional branches,
   nested conditions, parallel activities, rework loops, combinations and ambiguous descriptions.
5. Engine rules are never tuned against these cases. Run them only for milestone evaluations:
   `python -m benchmark.run_benchmark --mode <mode> --splits heldout`.
