## Independent engine evaluation

Only 'verified' cases support acceptance claims. 'spec' cases are a provisional baseline derived from the specification; 'draft' cases are indicative only.

Acceptance-eligible (verified) cases: **0**

### verified (0 cases)

No cases.

### spec (10 cases)

| Metric | Value |
|---|---|
| P1-scope cases | 2 |
| Exact model match | 1.0 |
| Task precision / recall / F1 (produced models) | 1.0 / 1.0 / 1.0 |
| Task F1, all P1 cases (declines count as 0) | 1.0 |
| Actor accuracy | 1.0 |
| Ordering agreement | 1.0 |
| False-positive decline rate | 0.0 (0) |
| Out-of-scope cases | 8 |
| Unsupported-construct detection | 1.0 (8/8) |
| All expected construct kinds detected | 8/8 |
| Flattened models | 0  |
| Clarification cases | 0 |
| Fatal semantic errors | 0  |

### draft (66 cases)

| Metric | Value |
|---|---|
| P1-scope cases | 32 |
| Exact model match | 0.7188 |
| Task precision / recall / F1 (produced models) | 0.982 / 1.0 / 0.9898 |
| Task F1, all P1 cases (declines count as 0) | 0.7733 |
| Actor accuracy | 1.0 |
| Ordering agreement | 1.0 |
| False-positive decline rate | 0.2188 (7) |
| Out-of-scope cases | 26 |
| Unsupported-construct detection | 0.9231 (24/26) |
| All expected construct kinds detected | 24/26 |
| Flattened models | 0  |
| Clarification cases | 8 |
| Clarification type precision / recall | 1.0 / 0.7 |
| Clarification cases declined | 8/8 |
| Invented models on clarification cases | 0 |
| Implicit conditions detected | 0.8333 (10/12) |
| Implicit conditions flattened | 0  |
| Control cases wrongly declined | 0.1429 (1/7) |
| Fatal semantic errors | 0  |

### heldout (0 cases)

No cases.

### Paraphrase consistency (all verification statuses)

12 paraphrases; consistency with the original wording: 0.5833

| Original | Consistent | Inconsistent (status) | Exact gold matches |
|---|---|---|---|
| DEV-01 | DEV-P09 | DEV-P07 (needs_clarification), DEV-P08 (needs_clarification) | 2/4 |
| DEV-02 | DEV-P10, DEV-P11 | DEV-P12 (needs_clarification) | 3/4 |
| TC-V1-01 | DEV-P01, DEV-P02 | DEV-P03 (ok) | 3/4 |
| TC-V1-05 | DEV-P04, DEV-P05 | DEV-P06 (needs_clarification) | 3/4 |
