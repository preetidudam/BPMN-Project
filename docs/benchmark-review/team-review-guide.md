# P1 Benchmark Team Review Guide

Guide for the team review of the 76 P1 benchmark cases in `backend/benchmark/cases/`.
The review decides which cases become **verified**. It does not change the engine, and
it does not freeze the benchmark; freezing follows `git-freeze-instructions.md` after
separate approval.

Related files in this folder:

| File | Purpose |
|---|---|
| `reviews.csv` | One row per reviewer, per case, per round (append-only) |
| `resolutions.csv` | One row per case, per round, recording the outcome (append-only) |
| `revisions.csv` | One row per change made to a gold model (append-only) |
| `decision-register.md` | The 14 team-level decisions that must be made before freezing |
| `git-freeze-instructions.md` | The freeze procedure (not to be run until approved) |
| `data-and-evaluation-code.md` | What is benchmark data and what is evaluation code |

---

## 1. Definitions

**Reviewed gold model**
A gold model that at least one reviewer has examined and recorded a decision on in
`reviews.csv`. A reviewed gold model may still be wrong or disputed.

**Verified benchmark case**
A case that meets every promotion criterion in section 4. "Verified" is a statement about
the benchmark data: the text, the gold model, the expected P1 status and the expected
ambiguities are an agreed, faithful reading of the text. It says nothing about the engine.

**Engine passing a verified case**
The engine's output on a verified case meets the agreed metric for the case's scope:
an exact gold match for a P1 sequential case, the correct decline for a case that P1 must
decline, the expected ambiguity for a clarification case. It is a statement about the
engine, measured against verified data. A verified case that the engine fails remains a
valid case; the failure is evidence about the engine.

Human approval of a gold model is never evidence that the engine is correct.

---

## 2. Review questions

Answer each question with `pass`, `fail` or `n/a` in `reviews.csv` (columns `q1_understood`
to `q7_text_only`). Explain every `fail` in `reasoning`.

| # | Question | Applies to |
|---|---|---|
| Q1 | Is the process description understood correctly? Do the case title and purpose match the text? | All cases |
| Q2 | Are task boundaries right (one task per business activity, nothing wrongly merged or split), and are task names and accepted aliases suitable? | Cases with a gold model |
| Q3 | Is each task assigned to the correct actor, and are the accepted alternative actor names justified by the text? | Cases with a gold model |
| Q4 | Are sequence and ordering correct, including decisions, merges, parallel paths and loops where present? | Cases with a gold model |
| Q5 | Is the expected P1 status right (`ok`, `needs_clarification`, `unsupported_construct`, `out_of_scope`, `no_process_found`)? | All cases |
| Q6 | Is clarification or unsupported-construct detection the right response, and are the expected ambiguity types complete and correct? | Clarification cases and cases P1 must decline |
| Q7 | Does the gold model contain only what the text states? Every task, actor, condition and end must be traceable to the text; anything inferred must be written in the case notes. | Cases with a gold model |

The expected P1 status is derived from each case's categories (see the case file); Q5 asks
whether that result is right for the text.

---

## 3. Review procedure

### 3.1 Before the review
1. Assign two reviewers to every case. Neither may be the case's author. Start with the
   P1 sequential cases and DEV-C01 to DEV-C18.
2. Do not share engine output for any case with the reviewers. Reviewers judge the text and
   the gold model only.
3. Settle the team-level decisions in `decision-register.md` that affect many cases
   (especially D1 to D6) before revising any gold model.

### 3.2 Blind review (round 1)
1. Each reviewer reviews their assigned cases independently and adds only their own rows to
   `reviews.csv`, with `blind` = `yes` and `round` = `1`.
2. Reviewers do not read each other's rows for a case until both have submitted.
3. `decision` is `approve` (gold correct as is), `revise` (gold must change; list the change
   in `proposed_gold_changes`) or `reject` (the case should leave the benchmark).

### 3.3 Comparing and resolving
1. For each case, compare the two round-1 rows.
2. If both decisions and all answers agree, add one row to `resolutions.csv` with
   `agreement` = `agree`.
3. If they disagree, a third reviewer or a team meeting decides. Add one row to
   `resolutions.csv` with `agreement` = `disagree`, the deciding person or meeting in
   `resolved_by`, and the reasoning.
4. `verification_status` is set only in `resolutions.csv`, never in `reviews.csv`.

### 3.4 Revising gold models
1. For every change a resolution requires, edit the case file and add one row to
   `revisions.csv` per changed field, with the value before and after and the file's SHA-256
   after the change.
2. If an original case's gold model changes, all its paraphrases return to `draft` and are
   reviewed again (TC-V1-01 → DEV-P01–P03; TC-V1-05 → DEV-P04–P06; DEV-01 → DEV-P07–P09;
   DEV-02 → DEV-P10–P12).
3. Revised cases get a second blind round (`round` = `2`) by both reviewers.

### 3.5 Append-only rule
Rows are never edited or deleted. A correction is a new row whose `supersedes` column holds
the ID of the row it replaces. The latest non-superseded row is the current one.

---

## 4. Criteria for promoting a case to verified

All must hold:

1. Two independent reviews (`blind` = `yes`), neither by the case's author, and neither
   reviewer has seen engine output for the case.
2. Q1 to Q7 pass in both reviews, or every failure is closed by a resolution and, where
   needed, a revision.
3. Every gold task, actor, condition label and end event can be pointed to in the text;
   anything inferred is written in the case notes and accepted in the resolution.
4. The mechanical checks pass on the final case file: it loads in the benchmark schema; the
   gold model passes `validate_process` and `validate_semantics`; XML generation works; the
   gold model scores as an exact match against itself. `test_benchmark_harness.py` runs
   these checks.
5. No open judgement question remains for the case (section 6).
6. A paraphrase is verified only if its original is verified with the same gold model.
7. `resolutions.csv` contains a current row for the case with `verification_status` =
   `verified`.

---

## 5. All 76 cases

★ = the case has a specific judgement question in section 6.
Dev-seen = used while building P1; engine scores on these cases are optimistic.
Gold tasks = number of tasks in the gold model ("–" = clarification case without a model).

| # | Case | Title | Status | Expected P1 status | Gold tasks | Flags |
|---|---|---|---|---|---|---|
| 1 | TC-V1-01 | Simple Order Fulfillment Linear Process | spec | ok | 4 | ★ dev-seen |
| 2 | TC-V1-02 | Employee Expense Reimbursement Decision | spec | unsupported_construct | 4 | |
| 3 | TC-V1-03 | Concurrent Employee Onboarding Setup | spec | unsupported_construct | 3 | ★ |
| 4 | TC-V1-04 | Document Quality Review and Revision Loop | spec | unsupported_construct | 4 | |
| 5 | TC-V1-05 | Cross-Departmental Commercial Loan Application | spec | ok | 5 | ★ dev-seen |
| 6 | TC-V1-06 | Vendor Registration Compliance Check and Approval | spec | unsupported_construct | 6 | |
| 7 | TC-V1-07 | Customer Support Ticket Resolution Workflow | spec | unsupported_construct | 5 | ★ |
| 8 | TC-V1-08 | Multi-Departmental Account Opening Verification | spec | unsupported_construct | 5 | |
| 9 | TC-V1-09 | End-to-End Procurement, Multi-Party Approval, and Quality Inspection | spec | unsupported_construct | 9 | ★ |
| 10 | TC-V1-10 | Ambiguous Natural Language Inquiry | spec | unsupported_construct | 3 | ★ |
| 11 | SAMPLE-01 | Employee Leave Request | draft | unsupported_construct | 4 | ★ |
| 12 | SAMPLE-02 | E-Commerce Order Fulfillment | draft | unsupported_construct | 5 | ★ |
| 13 | SAMPLE-03 | Mortgage Loan Application | draft | unsupported_construct | 6 | |
| 14 | SAMPLE-04 | IT Incident Resolution | draft | unsupported_construct | 7 | ★ |
| 15 | DEV-01 | Library Book Return (single actor) | draft | ok | 4 | ★ dev-seen |
| 16 | DEV-02 | Clinic Appointment (passive voice with agents) | draft | ok | 5 | dev-seen |
| 17 | DEV-03 | Product Return with Explicit Merge | draft | unsupported_construct | 5 | |
| 18 | DEV-04 | Purchase Approval Thresholds (else-if chain) | draft | unsupported_construct | 6 | ★ |
| 19 | DEV-05 | Job Application Screening (nested decision in a branch) | draft | unsupported_construct | 6 | ★ |
| 20 | DEV-06 | Restaurant Order (three parallel branches) | draft | unsupported_construct | 4 | |
| 21 | DEV-07 | Water Damage Repair (parallel block inside a decision) | draft | unsupported_construct | 6 | |
| 22 | DEV-08 | Laptop Provisioning (decision inside a parallel branch) | draft | unsupported_construct | 5 | ★ |
| 23 | DEV-09 | Thesis Review Loop | draft | unsupported_construct | 4 | ★ |
| 24 | DEV-10 | Insurance Claim (loop, parallel and decision combined) | draft | unsupported_construct | 9 | |
| 25 | DEV-11 | Order Handling (underspecified) | draft | needs_clarification | – | ★ |
| 26 | DEV-12 | Complaint Escalation (timer and missing branch) | draft | out_of_scope | – | ★ |
| 27 | DEV-13 | Invoice Processing (mixed active/passive voice) | draft | ok | 4 | ★ |
| 28 | DEV-14 | Quarterly Forecast (alias reference) | draft | ok | 3 | |
| 29 | DEV-15 | Machine Maintenance (subject pronoun) | draft | ok | 3 | |
| 30 | DEV-16 | Sample Testing (combined coordinated verbs) | draft | ok | 2 | ★ |
| 31 | DEV-17 | Visitor Reception (separate coordinated verbs) | draft | ok | 3 | ★ |
| 32 | DEV-18 | Truck Dispatch (before/after reordering) | draft | ok | 3 | |
| 33 | DEV-19 | Travel Request (phrasal verbs, recipient, object pronoun) | draft | ok | 4 | ★ |
| 34 | DEV-20 | Site Audit (light verbs) | draft | ok | 3 | |
| 35 | DEV-21 | Support Request (start trigger) | draft | ok | 3 | ★ |
| 36 | DEV-22 | Online Checkout (numbered list, system actor) | draft | ok | 4 | |
| 37 | DEV-23 | Project Initiation (noun-form activity) | draft | ok | 3 | ★ |
| 38 | DEV-24 | Loan Intake (condition-like words in plain steps) | draft | ok | 3 | ★ |
| 39 | DEV-25 | Claim Assessment (agentless passive among named actors) | draft | needs_clarification | – | |
| 40 | DEV-26 | Report Sign-off (two-referent pronoun) | draft | needs_clarification | – | |
| 41 | DEV-27 | Agreement Signature (ambiguous reference) | draft | needs_clarification | – | |
| 42 | DEV-28 | Patient Check (hedged step) | draft | needs_clarification | – | |
| 43 | DEV-29 | Parcel Handling (negated step) | draft | needs_clarification | – | ★ |
| 44 | DEV-30 | Company Profile (not a process) | draft | no_process_found | – | ★ |
| 45 | DEV-31 | Document Archiving (unanchored event) | draft | needs_clarification | – | |
| 46 | DEV-32 | Complaint Follow-up (timer) | draft | out_of_scope | – | |
| 47 | DEV-C01 | Expense Threshold | draft | unsupported_construct | 3 | ★ |
| 48 | DEV-C02 | Order Approval Threshold | draft | unsupported_construct | 3 | ★ |
| 49 | DEV-C03 | Purchase Routing | draft | unsupported_construct | 3 | ★ |
| 50 | DEV-C04 | Scholarship Eligibility | draft | unsupported_construct | 3 | ★ |
| 51 | DEV-C05 | Loyalty Discount Eligibility | draft | unsupported_construct | 3 | ★ |
| 52 | DEV-C06 | Renewal Deadline | draft | unsupported_construct | 3 | ★ |
| 53 | DEV-C07 | Late Assignment Penalty | draft | unsupported_construct | 3 | ★ |
| 54 | DEV-C08 | Permit Application Completeness | draft | unsupported_construct | 3 | ★ |
| 55 | DEV-C09 | Warranty Claim Receipt | draft | unsupported_construct | 3 | ★ |
| 56 | DEV-C10 | Caller Verification | draft | unsupported_construct | 4 | ★ |
| 57 | DEV-C11 | Online Account Identity Check | draft | unsupported_construct | 4 | ★ |
| 58 | DEV-C12 | Resident Parking Permit | draft | unsupported_construct | 3 | ★ |
| 59 | DEV-C13 | Eligibility Record (control) | draft | ok | 2 | ★ |
| 60 | DEV-C14 | Complete Application (control) | draft | ok | 2 | ★ |
| 61 | DEV-C15 | Identity Check (control) | draft | ok | 2 | ★ |
| 62 | DEV-C16 | Amount Calculation (control) | draft | ok | 2 | ★ |
| 63 | DEV-C17 | Deadline Announcement (control) | draft | ok | 2 | ★ |
| 64 | DEV-C18 | Enrollment (control) | draft | ok | 2 | ★ |
| 65 | DEV-P01 | Paraphrase of TC-V1-01 (passive voice) | draft | ok | 4 | |
| 66 | DEV-P02 | Paraphrase of TC-V1-01 (numbered list) | draft | ok | 4 | ★ |
| 67 | DEV-P03 | Paraphrase of TC-V1-01 (participle opener) | draft | ok | 4 | ★ |
| 68 | DEV-P04 | Paraphrase of TC-V1-05 (passive voice) | draft | ok | 5 | |
| 69 | DEV-P05 | Paraphrase of TC-V1-05 (heading and list) | draft | ok | 5 | |
| 70 | DEV-P06 | Paraphrase of TC-V1-05 ("after which") | draft | ok | 5 | ★ |
| 71 | DEV-P07 | Paraphrase of DEV-01 (passive voice) | draft | ok | 4 | |
| 72 | DEV-P08 | Paraphrase of DEV-01 (pronouns) | draft | ok | 4 | |
| 73 | DEV-P09 | Paraphrase of DEV-01 (numbered list) | draft | ok | 4 | ★ |
| 74 | DEV-P10 | Paraphrase of DEV-02 (active voice) | draft | ok | 5 | |
| 75 | DEV-P11 | Paraphrase of DEV-02 (numbered list) | draft | ok | 5 | ★ |
| 76 | DEV-P12 | Paraphrase of DEV-02 (relative clause) | draft | ok | 5 | ★ |

The held-out folder (`backend/benchmark/cases/heldout/`) contains no cases and is not part
of this review.

---

## 6. Case-specific judgement questions

Record each answer in the case's resolution (`resolutions.csv`). The "Team notes" column is
for discussion only; it is not the record.

### 6.1 Coordination policy conflicts
The approved P1 policy keeps coordinated verbs as separate tasks unless both verbs belong
to the same activity class and act on the same object. These gold models combine verbs the
policy splits. The policy itself is decision D1 in `decision-register.md`.

| Case | Text | Gold now | Question | Team notes |
|---|---|---|---|---|
| TC-V1-03 | "configures the system account and provisions hardware" | One task (frozen spec) | One task or two? | |
| TC-V1-10 | "the inquiry is processed and confirmed" | One task (frozen spec) | One task or two? | |
| TC-V1-10 | Generic actor | Staff, System, User, Staff/System, Operator accepted | Which generic actor names are acceptable? | |
| DEV-09 | "reviews the draft and writes feedback" | One task | One task or two? | |

### 6.2 Implicit-condition gold models (DEV-C01 to DEV-C12)
For each: confirm the text is conditional, confirm or correct the gold structure, and decide
how to treat any path the text does not state (decision D2).

| Case | Decision expressed | Gold structure | Open question | Team notes |
|---|---|---|---|---|
| DEV-C01 | Claim amount above 500? | Submit → XOR: above → Review → merge; otherwise → merge → Reimburse | A rejected review is not described; gold assumes review then reimburse | |
| DEV-C02 | Order value over 10,000? | Place → XOR: over → Approve → merge; otherwise → merge → Ship | Rejection by the director is not described | |
| DEV-C03 | Purchase under 1,000? | Request quote → XOR: under → Order directly → end; larger → Run tender → end | What follows the tender? Where does exactly 1,000 fall? | |
| DEV-C04 | Applicant eligible? | Apply → XOR: eligible → Interview → Award → end; not eligible → end | The ineligible path and whether every interviewed applicant is awarded are unstated | |
| DEV-C05 | Gold member? | Request → XOR: gold → Grant discount → merge; otherwise → merge → Complete sale | Non-members skipping the discount is inferred | |
| DEV-C06 | Received after the 15th? | Submit → XOR: late → Reject → end; on time → Process → end | Is a date check a decision rather than a timer? | |
| DEV-C07 | Submission late? | Upload → XOR: late → Apply penalty → merge; on time → merge → Grade | "Late" is not defined | |
| DEV-C08 | Application complete? | Submit → XOR: incomplete → Return → end; complete → Evaluate → end | No resubmission loop is stated, so none is modelled | |
| DEV-C09 | Receipt provided? | Send → XOR: no receipt → Decline → end; receipt → Repair → end | That the repair applies only to claims with a receipt is inferred | |
| DEV-C10 | Caller verified? | Call → Verify → XOR: unverified → Transfer → end; verified → Reset → end | Both outcomes stated | |
| DEV-C11 | Identity check passed? | Open → Check → XOR: failed → Refer → end; passed → Activate → end | Both outcomes stated | |
| DEV-C12 | District resident? | Apply → XOR: resident → Issue → merge; otherwise → merge → File | No rejection notice for non-residents; filing applies to all | |

### 6.3 Status and ambiguity questions

| Case | Question | Team notes |
|---|---|---|
| DEV-30 | Is a company profile ("founded", "employs", "located") always `no_process_found`, or a clarification case? (decision D3) | |
| DEV-11 | What is the expected P1 status (the engine declines it as unsupported because of "If the order is valid"), and what is the ideal response? (decision D4) | |
| DEV-11 | Are the expected ambiguity types (MISSING_ELSE_BRANCH, BRANCH_SCOPE, UNKNOWN_ACTOR) complete and correct? | |
| DEV-12 | What is the expected P1 status when both a condition and a timer appear, and what is the ideal response? (decision D4) | |
| DEV-12 | Are the expected ambiguity types (OUT_OF_SCOPE_CONSTRUCT, UNKNOWN_ACTOR, MISSING_ELSE_BRANCH, UNDEFINED_END) complete and correct? | |
| DEV-29 | "does not open damaged parcels": a negated step or an implicit condition? | |

### 6.4 Other judgement questions

| Case | Question | Team notes |
|---|---|---|
| TC-V1-01, TC-V1-05 | Can these spec cases be promoted to verified after team review? (decision D7) | |
| TC-V1-07 | Should "escalates the ticket to a tier-2 engineer" be its own task? | |
| TC-V1-09 | Who performs "the employee is notified"? | |
| SAMPLE-01 | Who notifies the employee of the rejection? | |
| SAMPLE-02 | Is "the order is marked completed" a task or the end event? | |
| SAMPLE-04 | Does the known-issue path also close the ticket? | |
| DEV-01 | Is "Place Book" acceptable without "on Shelf"? | |
| DEV-04 | Nested decisions or one three-way decision; three tasks named "Approve Request"? | |
| DEV-05 | Is the branch scope across sentences right? | |
| DEV-08 | Is software installation part of "configures the laptop"? | |
| DEV-13 | Actor name "Accounts Payable System" or "System"? | |
| DEV-16 | "examines and tests the sample": one task? | |
| DEV-17 | "greets the visitor and issues a visitor badge": two tasks? | |
| DEV-19 | Is "signs off the request" an approval (a hidden decision)? | |
| DEV-21 | Is "When a new support request arrives" the start event? | |
| DEV-23 | Who performs the approval: the steering committee or the project manager? | |
| DEV-24, DEV-C13 to DEV-C18 | Do these controls really contain no condition? Can "deadline" in DEV-C17 ever be a timer? | |
| DEV-P02, DEV-P09, DEV-P11 | Is a derived end event acceptable for a list without an explicit end? | |
| DEV-P03 | Is "Using the web portal" a step? | |
| DEV-P06, DEV-P12 | Are steps written as "after which…" or as a relative clause real steps? | |

All other cases still need the routine review in section 2 before they can be verified.
