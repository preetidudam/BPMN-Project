# Roadmap and development status

## Where the project is (December 2026)

| Area | State |
|---|---|
| Auth, projects, file upload (PDF/DOCX), bpmn-js editor, XML export | Working |
| BPMN XML + BPMNDI layout generator | Working |
| Structural validator | Working, wired to API |
| Semantic validator (soundness, gateway pairing, token-game simulation) | Built; **now wired to API** (was unused) |
| Rule engine **P1** (sequential processes, traceable evidence) | Built and tested; **now wired as first stage** (was unconnected) |
| Engine safety (new) | Implicit conditions ("Claims above 500 dollars are reviewed...") are detected and escalated instead of being flattened; descriptive text returns `no_process_found`. Benchmark (draft cases): flattened models 10 -> 0, fatal semantic errors 3 -> 0, invented models 1 -> 0, implicit-condition detection 0/12 -> 10/12. Run with `python -m benchmark.run_engine` |
| Benchmark harness (76 cases: frozen / dev / samples, held-out empty) | Built; team decisions D1-D7 still blank |
| AI provider | Gemini removed; **DeepSeek only**, escalation-only |
| AI cost control | Per-user limits (`quota.py`: `AI_MAX_PER_MINUTE`, `AI_DAILY_LIMIT`), charged only when an AI call is actually made |
| `POST /api/refine` | Backend done and tested: edit a model from plain language, validated, not auto-saved. **Not yet in the UI** |

**Current phase: end of P1.** The engine covers sequences only. P2 (exclusive gateways), P3 (parallel), P4 (loops) are not started, so conditionals still go to the AI.

## Where AI is used, and where it is not

Used: extracting processes with conditions, parallel steps, loops or ambiguous wording (the rule engine declines these), with validator-guided self-correction.
Not used: sequential processes, layout, XML, validation, scoring, auth, storage.

## Next steps, in priority order

1. **Settle benchmark decisions D1-D7** (`docs/benchmark-review/decision-register.md`), commit the freeze, and fill `cases/heldout/`. Without this no accuracy claim is defensible.
2. **Measure DeepSeek** with `benchmark.run_benchmark --mode recorded` on frozen + dev cases; record critical-error rates. Decide whether `deepseek-reasoner` is worth its cost for loops/parallel.
3. **Engine P2 then P3 then P4**, so fewer requests need AI. The implicit-condition detector is lexical, so expect misses on unusual wording; the engine also still declines 7 sequential cases (false-decline rate 0.22), which only costs an AI call.
4. **BPMN conformance**: add subprocess, message/timer/error events, boundary events, data objects, pools with message flows, per-lane swimlane export; validate output XML against the official BPMN 2.0 XSD.
5. **Connect `/api/refine` to `AiAssistantPanel`** (currently every message calls `/api/generate`). Needs a product decision: is a follow-up message an edit or a new process? Canvas edits live in XML, so the UI must send the current model (or XML parsed to a model) with each edit.
6. **Production readiness**: Alembic migrations, Redis-backed quota for multi-worker deploys, request logging, Dockerfile + CI (pytest, oxlint, vite build), frontend tests, PostgreSQL by default, async DB, remove committed `bpmn_users.db`.
7. **Security follow-ups**: rotate the Gemini key that was in the uploaded `backend/.env`; add `.env` and `*.db` to the archive exclusions; password strength rules; refresh tokens.

## Known issues

- Frontend was not rebuilt here (`node_modules` not in the upload); run `npm install && npm run build`.
- `test_all_feedback_loops_live.py` and `verify_live_servers.py` need running servers and a live key.
- `test_api_endpoints.py` / `test_feedback_loops.py` call a live server and fail offline.
