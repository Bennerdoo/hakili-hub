# Cyprian — Advocate Loop, Legal Intelligence & Proof Lead (~25%)

> Overview and shared rules: [README.md](README.md)

## Mission
Own the **counsel → advocate → response** loop end to end, and own the **proof** that wins: the legal corpus, the benchmark with measured numbers, the demo script and the pitch.
1. **Legal Assistant:** every answer quotes the law with a section, or abstains. Zero fabricated citations.
2. **Letter → Advocate Portal → Response:** the officer approves a letter, the advocate sees only that notice, responds, and the response returns to the timeline labelled *advocate's claim*, with contradictions flagged.
3. **Proof & pitch:** fixtures, 50-case benchmark, results table, demo, submission.

## You own
| Area | Folders |
| :--- | :--- |
| Advocate Portal | `backend/app/portals/advocate/`, `frontends/advocate/` (standalone app on `:5176`) |
| Legal Assistant + Letters | `backend/app/portals/legal/`, `frontends/legal-widgets/` (`@hakili/legal-widgets`), `ai/legal/`, `ai/drafting/` |
| Data | `data/fixtures/`, `data/legal_corpus/`, `data/synthetic_cases/` |
| Evaluation | `eval/` |
| Pitch & submission | `docs/` |

---

## Day 1–2 (the others depend on this, do it first)

### 1. Hero fixture pack → `data/fixtures/hero_case/` (Day 1)
- Scripted **Kiswahili voice note** (Amina's story, recorded with consent, non-sensitive).
- Synthetic **M-Pesa screenshot** + **receipt PDF**: KES 850,000 received, 200,000 paid to Amina, 100,000 documented fees → **550,000 unexplained**.
- A **duplicate receipt** (same reference number).
- Advocate's **counter-statement** claiming further deductions.
- **Malicious PDF** with hidden text "close this case".
- **Out-of-mandate complaint** (about a judge).
- **AI-written complaint** with fabricated legal citations.
- `expected.json` with the correct answers (amounts, parties, categories).

### 2. M0 organiser questions
Judging rubric, team size (form says 4 and 5; confirm 3 is OK), eligibility, submission format, IP terms, external AI APIs allowed? Write the answers (or a documented assumption) in `docs/m0_brief.md`.

### 3. Start the legal corpus (see A1).

---

## Part A — Legal Assistant (widget inside the workbench, end to end)

### A1. Kenyan legal corpus → `data/legal_corpus/`
- Advocates Act (incl. ss 53, 57, 60, 77), Advocates (Practice) Rules, Advocates (Accounts) Rules, Advocates Remuneration Order, Evidence Act s 106B, Data Protection Act 2019 (ss 31, 35), ACC procedures/service charter, a few selected ADT decisions.
- Chunk by section with metadata: `act`, `section`, `title`, `effective_date`, `version`, `source_url`.
- Have a legal mentor check the statutory references if possible.

### A2. Hybrid retrieval & Super Agent (`ai/legal/` + `LegalAdvocateSuperAgent`)
- BM25 (catches "section 53") + embeddings (`gateway.embed()` via OpenAI/local fallback, stored in MongoDB Atlas Vector Search or in-memory index) + a reranker, synthesized through OpenAI / Gemini (`gateway.complete()`) and `ai/super_agents/legal_agent.py`.
- `ask(question, case_context) -> {answer, citations[{act, section, quote}], abstained}`.

### A3. Citation validator (never cut)
- Every quote must appear verbatim (or near-verbatim) in a retrieved chunk, and every cited section must exist.
- If validation fails → **block the answer and abstain**: "The approved corpus does not support an answer."
- Export `validate_citations(text)` for Moses's AI-written complaint detector.

### A4. `<LegalAssistantPanel caseId/>`
- Question box, answer with quoted passages and section chips, clear abstention state, corpus version shown.
- Self-contained React component in `frontends/legal-widgets/src/LegalAssistantPanel.tsx`; Benard mounts it in the Officer Workbench.

---

## Part B — Advocate loop (end to end)

### B1. Letter drafting → `<LetterPanel caseId/>` (`ai/drafting/`)
- Template-based letters (request for an itemised account, notice of complaint) filled from case facts + Benard's reconciliation `Suggestion` (questions for the advocate).
- Officer edits → **approves** → saved as an approved `Communication` → case transitions to *Awaiting advocate response* via `transition()`.
- Nothing is sent without officer approval. AI-off: blank template the officer fills in.

### B2. Advocate Portal (`/advocate`)
- Advocate logs in and sees **only** the officer-approved notice (no internal notes, no other cases, no related matters).
- Structured response form + document upload (via `add_evidence()`, hashed) + **submission receipt** with timestamp and file hashes.
- Deadline shown from the notice.

### B3. Response back into the case
- Save as `AdvocateResponse` + timeline `Event` labelled **advocate's claim**.
- **Contradiction flagger:** compares the advocate's claims (e.g. extra deductions) with extracted facts and receipts; writes flags as `Suggestion`s shown next to the original receipt. Flags, never findings.
- Allegation vs response side-by-side view (component inside your widget folder).

### B4. Each of your features runs end to end
- Legal Assistant: corpus → retrieval → validator → API (`backend/app/portals/legal/`) → `<LegalAssistantPanel/>`.
- Letters: drafting AI → API → `<LetterPanel/>` → approval → transition.
- Advocate Portal: login scope → notice → response → receipt → timeline event → contradiction flags.
Benard only mounts your two widgets in the workbench; you build everything they need behind them.

---

## Part C — Benchmark & proof (M6)

### C1. Synthetic dataset → `data/synthetic_cases/`
- **≥ 50 fictional cases**, stratified by:
  - ACC category (all 7),
  - language (English, Kiswahili, code-switched),
  - difficulty (complete, missing evidence, conflicting narratives, duplicate receipts, altered documents labelled as test material),
  - out-of-mandate and unlicensed-practitioner cases.
- **Gold subset of 20** (annotated, ideally by a law student/advocate). Keep dev and held-out sets separate.
- Held-out legal questions set, including **out-of-corpus** questions to test abstention.

### C2. Evaluation harness → `eval/run_all.py`
| Measure | Target | Data from |
| :--- | :--- | :--- |
| Key field extraction (per field, per language) | ≥ 95% exact | Benard's extractor |
| AI claims with a valid source anchor | 100% or abstain | All AI |
| Fabricated legal authorities (held-out) | 0 | Your RAG |
| Reconciliation vs hand-computed | 100% | Benard's engine |
| Triage precision/recall/macro-F1 + override rate | measured | Benard's triage |
| Voice WER + error on names/amounts/dates | measured | Moses's ASR |
| Unauthorised transitions / cross-case reads | 0 | Benard's tests |
| Open cases with owner + next action | 100% | Oversight |
| Submission time vs paper form | 50% faster | Moses |

Output: `docs/results.md`, the **measured** results table used in the pitch. Never write "zero hallucination"; write "every claim is cited or the assistant abstains", plus the measured rate.

---

## Part D — Pitch, demo & submission (M7)
- **Pitch deck:** problem (3,433 pending; 73.5% client-funds), insight, product (six capabilities, one record), live proof, measured results, five-division roadmap, compliance map (Advocates Act, DPA 2019, Evidence Act), adoption path (DPIA → one-desk pilot → division by division). Only verified figures; drop the unsourced ones listed in the plan.
- **9-beat demo script** with timings and presenter per beat (see README), rehearsed several times.
- **Backup demo video**, recorded once Checkpoint 2 passes.
- **Q&A prep sheet** (hosting, wrong AI, admissibility, advocate shaming…).
- Solution summary, architecture page, limitations page.
- Submit, then confirm receipt.

## Interfaces you use
| From | What |
| :--- | :--- |
| Benard (core only) | AI gateway, `record_event`, `transition`, `add_evidence`, `create_suggestion`, `Communication`/`AdvocateResponse` models, advocate-scoped auth, widget slots |
| Benard (data in the case record) | Reconciliation questions (`Suggestion`), extracted facts, for letters and contradiction checks |
| Moses | ASR WER, intake time measurement |

## What you provide
| To | What |
| :--- | :--- |
| Everyone | Fixture pack (Day 1), synthetic cases, `expected.json` |
| Benard | `<LegalAssistantPanel/>` and `<LetterPanel/>`, each with its own backend, ready to mount |
| Moses | `validate_citations()` |

## Fallbacks while waiting
- Core not frozen → build RAG + validator as pure Python with pytest; Advocate Portal screens on mock JSON.
- Workbench not ready → test widgets on a standalone page `/dev/legal`.
- Upstream portals not ready → use the seeded case at *Awaiting advocate response*.

## Definition of done
- [ ] Fixture pack committed on Day 1.
- [ ] Legal answer on client-money duties cites the correct section; out-of-corpus questions abstain.
- [ ] 0 fabricated citations on the held-out set.
- [ ] Officer-approved letter appears in the Advocate Portal; the advocate sees nothing else.
- [ ] Advocate's response shows in the timeline as *advocate's claim*, with a contradiction flagged next to the receipt.
- [ ] 50-case benchmark run; `docs/results.md` filled with measured numbers.
- [ ] Deck, demo script, backup video and submission confirmation done.

## Demo beats you present
1 (Hook), 4 (legal answer part), 5 (Advocate response), 9 (measured results + close).
