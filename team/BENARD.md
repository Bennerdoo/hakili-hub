# Benard — Lead Architect: Shared Core + Officer Workbench (~50%)

> Overview and shared rules: [README.md](README.md)

## Mission
Build the foundation everyone else stands on, and own the **Officer Workbench**, where the hero feature (Funds Reconciliation) lives. Two jobs:
1. Freeze the core fast enough that Moses and Cyprian are never blocked.
2. Make the counsel → reconciliation → settlement → referral journey bulletproof.

## You own
| Area | Folders |
| :--- | :--- |
| Shared core | `backend/app/core/`, `frontends/shared/` (`@hakili/shared`) |
| Officer Workbench | `backend/app/portals/workbench/`, `frontends/workbench/` (standalone app on `:5173`) |
| Evidence AI | `ai/evidence/` (OCR, extraction, integrity flags, injection guard) |
| Triage + drafting AI for the workbench | `ai/triage/`, `ai/workbench_drafting/` (chronology + referral summary) |
| Infrastructure | `infra/`, `docker-compose.yml`, seed scripts, CI |

---

## Part A — Shared core (Day 1–2, top priority)

### A1. Repo and infrastructure
- Monorepo layout as listed in [README.md](README.md#folder-ownership).
- `docker-compose.yml`: MongoDB Atlas (`MONGODB_URI`, plus optional `local-mongo` profile), MinIO, Redis + worker, FastAPI, 4 independent Vite frontends.
- `make up`, `make seed`, `make reset`, `make test`.
- `POST /api/admin/reset-seed` (demo reset button).

### A2. Data model (MongoDB Atlas via PyMongo)
All 19 entities from the plan stored as MongoDB collections (`ensure_indexes()` in `backend/app/core/db.py`, with automatic `mongomock` fallback for offline unit tests). Rules:
- Money = exact 2-decimal `Decimal` string (`to_money_str`) + `currency` field. Never floats.
- `timestamptz` everywhere. Uncertain dates get an explicit `date_precision` field.
- Duplicates are **linked** (`duplicate_of_id`), never merged.
- `Evidence`: `sha256`, `storage_key`, `mime`, `uploaded_by`, `provenance`, `quarantined`.
- `ExtractedFact`: `value`, `file_id`, `page`, `bbox`, `confidence`, `model_version`, `review_status`, `reviewer_id`.
- `Suggestion`: `kind`, `payload`, `source` (which AI role), `status` (pending/accepted/rejected), `decided_by`.
- `AuditEvent`: `prev_hash`, `hash`, `actor`, `action`, `entity`, `payload`, `at`.

### A3. State machine
- An explicit transitions table in code: `(from_status, to_status, allowed_roles, requires_reason)`.
- Every transition writes an `Event` + an `AuditEvent` (who, why, when).
- Public status mapper → *Received, Under review, More information needed, Awaiting response, Resolution meeting, Referred for disciplinary proceedings, Outcome communicated*.
- The `ai` actor **cannot** call `transition()`. Enforce this in code and prove it with a test.

### A4. Auth and permissions
- Roles: `complainant`, `registry`, `counsel`, `ihadr_officer`, `prosecutor`, `advocate`, `leadership`, `auditor`, `admin`.
- Case-level access: an officer sees only assigned cases (registry sees the queue); an advocate sees only cases with an approved notice addressed to them.
- Simple JWT login with seeded demo users and a role switcher for the demo.
- Global `AI_ENABLED` flag, exposed at `GET /api/config`.

### A5. Core services (the public API for other portals)
```python
create_case(data, actor) -> Case
transition(case_id, to_status, actor, reason) -> Event
add_evidence(case_id, file, actor, source) -> Evidence   # hashes + stores in MinIO
record_event(case_id, kind, visibility, payload, actor) -> Event
create_suggestion(case_id, kind, payload, source) -> Suggestion
audit(actor, action, entity, payload) -> AuditEvent
verify_audit_chain() -> {ok, first_broken_id}
```

### A6. AI gateway, MsingiAI voice client, Super Agents & mock adapters
- `ai/gateway.py`: `complete(prompt, ...)`, `embed(texts)` wired to **OpenAI** + **Google Gemini** with automatic failover, mandatory PII redaction, and `AI_ENABLED=false` fallback.
- `ai/voice/msingi.py`: **MsingiAI Sauti** ASR & TTS adapter (`transcribe_audio`, `synthesize_speech`) ready for Moses's voice intake.
- `ai/super_agents/`: bounded multi-step Super Agents (`CaseIntelligenceSuperAgent` in Workbench via `POST /api/workbench/cases/{id}/super-agent/run`, plus `IntakeVoiceSuperAgent` and `LegalAdvocateSuperAgent` contracts). Proposal-only; never change case status.
- Adapters behind interfaces, each returning `simulated: true`: `LSKAdapter`, `NotifyAdapter` (SMS/USSD/WhatsApp), `ADTAdapter`, `IdentityAdapter`.

### A7. Shared UI workspace (`@hakili/shared`) & 4 independent portal apps
- `frontends/` npm workspace with 4 independent Vite + React + TS + Tailwind apps (`workbench:5173`, `mwananchi:5174`, `oversight:5175`, `advocate:5176`) plus `@hakili/shared` and `@hakili/legal-widgets`.
- Flat, high-contrast utilitarian style with very slightly rounded (`4px`) card/button corners, zero gradients, zero glowing pills.
- EN/SW i18n, `<SimulatedBadge/>`, `<AiOffBanner/>`, `<ClaimLabel type="allegation|advocate_claim|finding"/>`, `<CharterClockBadge/>`, `<StatusTag/>`, and prototype footer.

### A8. Stage-snapshot seed
Amina's case at every stage (see README), plus demo users, 2 officers (one with a conflict at the advocate's firm), 1 advocate and ~10 background cases.

**Gate (end of Day 2 / M1):** an officer can move a case through every state by hand, unauthorised transitions fail in tests, every action is in the audit log, and AI is off. Then announce **"core frozen"** to the team.

---

## Part B — Officer Workbench (end to end)

### B1. Registry queue
- Queue of new cases: filters, age, charter clock, suspected duplicates (linked).
- LSK lookup result (Simulated badge). Not on the roll → **unlicensed-practice track**.
- Assignment with a **conflict-of-interest check** (blocks the conflicted officer, logs it, assigns another).
- **Related matters** panel (assigned officer only; *pending* and *determined* labelled separately; no ranking).
- **Triage assistant (yours end to end, `ai/triage/`):** a background job runs when a case arrives. It proposes multi-label ACC categories, an out-of-mandate suggestion and missing items, saved as `Suggestion`s. You build the panel where the officer accepts or overrides them. Overrides are logged and the override rate goes to Cyprian's benchmark.

### B2. Case Portrait
- Source-linked timeline, parties and evidence matrix (allegation × evidence available × evidence missing).
- **Click-to-source viewer:** opens the PDF/image at the exact page with the `bbox` highlighted.
- Every statement is labelled *allegation*, *advocate's claim* or *officer finding*.
- Owner, next action and blocker are always visible and editable.

### B3. Evidence intelligence (`ai/evidence/`)
- PyMuPDF for text PDFs, Tesseract/PaddleOCR for scans and screenshots (M-Pesa, bank slips, receipts, fee notes).
- Extracts parties, dates, amounts and references, each with an anchor `(file, page, bbox)` and a confidence score.
- Side-by-side original vs extraction, **Accept / Correct / Reject**, with provenance stored.
- **Integrity flags:** duplicate receipt reference, OCR amount ≠ claimed amount, metadata mismatch. Flags only, never findings.
- **Prompt-injection guard:** uploaded text is data only. Detect instruction-like content (e.g. "close this case"), quarantine the file, log an audit event, and take no action.

### B4. Funds Reconciliation (hero feature, never cut)
- Pure `Decimal` engine over **officer-approved** `FinancialEntry` rows. The LLM never does arithmetic.
- Outputs: **received**, **paid to client**, **documented fees**, **unexplained difference**. Duplicate references removed.
- Every figure is clickable and opens its source.
- Generates suggested questions for the advocate (handed to Cyprian's Letter panel as a `Suggestion`).
- Permanent caveat: *"A difference is not proof of misconduct."*
- Hero test: 850,000 − 200,000 − 100,000 = **550,000** unexplained, exactly.

### B5. Settlement & referral (IHADR)
- Settlement terms, instalments, non-financial obligations.
- Proof-of-payment upload → officer verifies → instalment marked paid.
- A missed due date raises a **default flag** (a flag only; no auto-escalation).
- **Chronology + referral summary drafts (`ai/workbench_drafting/`):** generated from approved case facts and templates, shown in the referral screen for the officer to edit and approve.
- **Officer-approved referral** → bundle export (ZIP): evidence index, SHA-256 per file, approved chronology + referral summary, and a **draft s106B certificate** watermarked *DRAFT*. ADT submission via the simulated adapter.

### B6. Accountability in the workbench
- Every open case must have `owner`, `next_action`, `blocker`. The workbench forces the officer to set them and shows them on every case.
- Charter clocks: file opening **7 days**, preliminary inquiry **30 days**, forward to Tribunal **90 days**, labelled *service-charter target* (not statutory). Shown per case in the workbench; the start/due dates are stored in core `cases` documents.
- You do **not** build the Oversight View's endpoints or screens. Moses builds both by querying core MongoDB collections read-only and calling `verify_audit_chain()`.

### B7. Mounting Cyprian's widgets
- Add a slot in the Case Portrait for `<LegalAssistantPanel caseId/>` and `<LetterPanel caseId/>`. Cyprian owns the code; you only mount them.

---

## Part C — Integration, hardening, delivery (M6–M7)
- Verify MongoDB Atlas indexes and run the full journey on a fresh seed at each checkpoint.
- Pytest security suite: 0 unauthorised transitions, 0 cross-case reads, AI cannot change status, injection PDF ignored, audit tamper detected, full manual flow with `AI_ENABLED=false`.
- README run instructions; someone outside the team runs it from scratch.

## Interfaces you provide to others
| To | What |
| :--- | :--- |
| Moses | `create_case`, `add_evidence`, `create_suggestion`, LSK + Notify adapters, read-only access to core MongoDB collections, `verify_audit_chain()` |
| Cyprian | `record_event`, `transition`, `Communication` + `AdvocateResponse` models, advocate-scoped auth, widget slots, AI gateway |

## What you depend on
| From | What | Fallback while waiting |
| :--- | :--- | :--- |
| Cyprian | `data/fixtures/hero_case/` (Day 1) | Create one quick receipt PDF yourself |
| Cyprian | Legal + Letter widgets | Placeholder card in the slot |

## Definition of done
- [ ] Core frozen by end of Day 2; Moses and Cyprian have built against it.
- [ ] Hero case reconciles to KES 550,000 and every figure opens its source.
- [ ] A duplicated receipt is flagged; the injection PDF is quarantined and logged.
- [ ] Conflicted officer is blocked at assignment.
- [ ] Settlement default → officer-approved referral → bundle with hashes + draft s106B.
- [ ] Tampering with one audit row is detected.
- [ ] Whole workbench works with AI off.
- [ ] Extraction accuracy measured and handed to Cyprian for the results table.

## Demo beats you present
3 (Registry), 4 (Case Portrait + Reconciliation), 6 (Resolution), 7 (malicious PDF). 
