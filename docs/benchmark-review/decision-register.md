# Benchmark Decision Register

Team-level decisions that must be made before the P1 benchmark can be frozen. Each one
changes case-file content, the fingerprint, or the meaning of the results.

Decision fields are intentionally blank. Record the decision, the reasoning, who decided and
when; once decided, an entry is changed only by adding a dated amendment below it.

---

### D1. Coordination policy and the three conflicting gold models
**Context:** The approved P1 policy keeps coordinated verbs as separate tasks unless both
verbs are in the same activity class and act on the same object. TC-V1-03 ("configures the
system account and provisions hardware"), TC-V1-10 ("processed and confirmed") and DEV-09
("reviews the draft and writes feedback") combine verbs the policy splits.
**Options:** keep the gold models and widen the policy; keep the policy and change the gold
models (TC-V1-03 and TC-V1-10 are frozen spec cases, see D7); decide case by case.
**Affects:** case files, engine policy for later fix groups, paraphrase gold models.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D2. Gold models for DEV-C01 to DEV-C12 and unstated paths
**Context:** Several implicit-condition texts leave a path unstated (for example a rejected
review in DEV-C01, the ineligible path in DEV-C04, what follows the tender in DEV-C03).
**Options:** keep the current assumption and document it; add the missing path; rewrite the
text; turn the case into a clarification case.
**Affects:** case files, P2 evaluation.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D3. DEV-30: company profile text
**Context:** "The company was founded in 1998 and employs 300 people. Its headquarters are
located in Pune." Expected P1 status is currently `no_process_found`.
**Options:** keep `no_process_found`; expect a clarification instead.
**Affects:** case file, false-acceptance measurement.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D4. Expected P1 status versus ideal response (DEV-11, DEV-12)
**Context:** DEV-11 is labelled as a clarification case, but P1 declines it because of "If the
order is valid". DEV-12 is labelled `out_of_scope`, but also contains a condition. The case
format holds one expected status, so it mixes "what P1 should do" with "what the final
system should do".
**Options:** add separate fields for the P1 expected status and the ideal response (needs a
benchmark schema change and case-file edits before the freeze); record the distinction only
in the ledger and leave the case files as they are.
**Affects:** case files or ledger, schema, clarification metrics.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D5. Where verification status lives
**Context:** Each case file has a `verification.status` field. Changing it changes the file's
fingerprint.
**Options:** set statuses in the case files before the freeze commit; keep statuses only in
`resolutions.csv` and leave the files' status as `spec`/`draft`.
**Affects:** case files, fingerprint, how the benchmark runner groups results.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D6. Line-ending policy and the official fingerprint method
**Context:** All 76 case files use CRLF line endings and Git on the development machine has
`core.autocrlf=true`. A byte-based fingerprint does not reproduce on machines with other
settings.
**Options:** adopt the normalized fingerprint (CRLF converted to LF before hashing) plus the
Git tree ID as the official references; additionally add a `.gitattributes` rule pinning the
case files to one line ending (a project configuration change needing its own approval).
**Affects:** fingerprint, reproducibility.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D7. Frozen specification cases (TC-V1-01 to TC-V1-10)
**Context:** These cases come from `V1_BPMN_BENCHMARK_SPECIFICATION.md` (frozen v1.0.0) and have
status `spec`. D1 may require changing two of them.
**Options:** spec cases may be changed only through a spec changelog entry; spec cases may be
promoted to `verified` after the same review as draft cases; spec cases stay a separate
provisional baseline and are never promoted.
**Affects:** case files, specification document, acceptance reporting.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D8. Ledger location and format
**Context:** The ledger templates are in `docs/benchmark-review/` (`reviews.csv`,
`resolutions.csv`, `revisions.csv`).
**Options:** keep them there and commit them together with the freeze; keep them in a shared
spreadsheet and export to these CSV files at the freeze; commit them separately.
**Affects:** traceability of the freeze.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D9. Reviewer roster, blind protocol and tie-breaking
**Context:** Every case needs two independent reviewers who are not its author and have not
seen engine output.
**Options:** name the reviewers per case group; name who decides disagreements (a third
reviewer, or a team meeting with a quorum).

- Decision:
- Reviewers:
- Tie-breaker:
- Decided by:
- Date:

### D10. Version name
**Context:** The specification is frozen v1.0.0. The proposed name for the reviewed P1
benchmark is `benchmark-v1.1-dev`.
**Options:** adopt that name; choose another scheme and define how it relates to v1.0.0.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D11. Recording the evaluation code version
**Context:** Benchmark scores depend on the evaluation code (`backend/benchmark/compare.py`,
`engine_eval.py`, `run_benchmark.py`, `gold_schema.py`) and on `backend/semantic_validator.py`,
which are not committed. See `data-and-evaluation-code.md`.
**Options:** commit the evaluation code before the freeze and record its commit in the freeze
tag; record file hashes of the evaluation code in the freeze record; freeze the data only.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D12. Rejected cases
**Context:** A review may reject a case.
**Options:** delete the case file before the freeze; keep it with status `rejected` and exclude
it from metrics; move it to an archive folder outside `cases/`.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D13. Paraphrase propagation rule
**Context:** Paraphrases share their original's gold model.
**Proposed rule:** a paraphrase can be verified only if its original is verified with the same
gold model; if the original's gold model changes, its paraphrases return to `draft`.
**Options:** adopt as proposed; adopt with changes.

- Decision:
- Reasoning:
- Decided by:
- Date:

### D14. Tuning use of DEV-C cases
**Context:** DEV-C01 to DEV-C18 are development cases. If they are used while building the
implicit-condition fixes (Group B), their scores become development-seen.
**Options:** keep them as tuning data and report them as development-seen afterwards; keep a
subset untouched for evaluation; rely on the held-out set for unbiased measurement.

- Decision:
- Reasoning:
- Decided by:
- Date:
