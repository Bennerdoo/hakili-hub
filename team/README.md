# Hakili-hub — Team Roles Overview

> Source of truth for the product: [Hakili-hub Combined Hackathon Implementation Plan.md](../Hakili-hub%20Combined%20Hackathon%20Implementation%20Plan.md)
> Brand everything as **Hakili-hub** (the plan still says "HakiFlow"). Footer on every screen: *"Independent prototype — synthetic data only."* No ACC or government logos.

## How we split the work: vertical slices

Each person owns **whole portals end to end**: UI, API routes, AI pieces, tests, seed data and the demo beat.

> [!IMPORTANT]
> **Golden rule: whoever owns a screen owns the API and the AI behind it.** Nobody builds a backend endpoint for someone else's screen, and nobody builds a screen for someone else's endpoint. The only shared code is the core (below), which is infrastructure, not features.

Portals never call each other. They only read and write the **shared case record** through the **core** that Benard builds first.

| Person | Share | Owns end to end | Role file |
| :--- | :---: | :--- | :--- |
| **Benard** | ~50% | Shared core + **Officer Workbench** | [BENARD.md](BENARD.md) |
| **Moses** | ~25% | **Mwananchi (citizen) Portal** + **Oversight View** | [MOSES.md](MOSES.md) |
| **Cyprian** | ~25% | **Advocate Portal** + Legal Assistant & Letter panels + benchmark & pitch | [CYPRIAN.md](CYPRIAN.md) |

## The shared core (owner: Benard, frozen by end of Day 2)

Everyone builds on top of this. Nobody else edits `backend/app/core/`. Changes go through a short PR that the other two review.

- **Data model:** Case, Party, Representation, Allegation, Evidence, ExtractedFact, FinancialEntry, Event, Task, Communication, AdvocateResponse, Decision, Referral, Settlement, Obligation, PaymentVerification, ConflictDeclaration, Suggestion, AuditEvent. Money is `Decimal` + currency. Timestamps include time zones.
- **State machine:** ACC statuses, the roles allowed on each transition, and the mapping to public status.
- **Auth and permissions:** roles, case-level access, and the global `AI_ENABLED` switch.
- **Evidence vault:** MinIO storage with a SHA-256 hash on upload, plus a hash-chained audit log.
- **Core service functions:** `create_case()`, `transition()`, `add_evidence()`, `record_event()`, `create_suggestion()`, `audit()`.
- **AI gateway:** provider-agnostic (`OpenAI` + `Google Gemini` with automatic failover), with PII redaction before any external call.
- **Voice adapter:** MsingiAI Sauti ASR & TTS (`ai/voice/msingi.py`) for Kiswahili/English audio.
- **Bounded Super Agents (`ai/super_agents/`):** multi-step orchestrators per portal (proposal-only, never mutate case status).
- **Mock adapters (each returns `simulated: true`):** LSK lookup, SMS/USSD/WhatsApp, ADT submission, eCitizen.
- **App shell (`@hakili/shared`):** Four independent Vite + React + TS + Tailwind portal apps (`workbench` on `:5173`, `mwananchi` on `:5174`, `oversight` on `:5175`, `advocate` on `:5176`) sharing a lightweight UI/API workspace (`frontends/shared/`). Each portal defaults to its own user so all four can stay logged in simultaneously without token clashes. Includes EN/SW i18n, slightly rounded institutional cards, "Simulated" badge, "AI off" banner, and prototype footer.
- **Stage-snapshot seed:** the hero case (Amina) seeded at every stage of the journey.

## Folder ownership

```
backend/app/core/                 -> Benard
backend/app/portals/workbench/    -> Benard
backend/app/portals/mwananchi/    -> Moses
backend/app/portals/oversight/    -> Moses
backend/app/portals/advocate/     -> Cyprian
backend/app/portals/legal/        -> Cyprian   (legal assistant + letters API)
frontends/shared/                 -> Benard    (shared shell, API/auth client, UI kit)
frontends/workbench/              -> Benard    (independent app on :5173)
frontends/mwananchi/              -> Moses     (independent app on :5174)
frontends/oversight/              -> Moses     (independent app on :5175)
frontends/advocate/               -> Cyprian   (independent app on :5176)
frontends/legal-widgets/          -> Cyprian   (workspace package mounted inside workbench)
ai/gateway.py  ai/voice/msingi.py  ai/super_agents/  -> Shared AI core (Benard)
ai/intake/  ai/asr/               -> Moses
ai/evidence/  ai/triage/  ai/workbench_drafting/  -> Benard
ai/legal/  ai/drafting/           -> Cyprian
data/fixtures/  data/legal_corpus/  eval/  docs/  -> Cyprian
infra/  docker-compose.yml        -> Benard
```

## How portals hand off (only through the case record)

| From → To | What crosses | Through |
| :--- | :--- | :--- |
| Mwananchi → Workbench | New complaint, audio, transcript, hashed evidence | `Case` (Received), `Evidence` |
| Workbench → Advocate | Officer-approved notice | `Communication` (approved) + transition |
| Advocate → Workbench | Response + documents | `AdvocateResponse`, `Event` labelled *advocate's claim* |
| Workbench → Oversight | Owners, blockers, clocks, decisions | Read-only queries, `AuditEvent` |
| Any AI → Officer | Proposals only | `Suggestion`. AI never writes case status |

## Rules that keep us independent

1. **Stage-snapshot seed.** `make seed` creates Amina's case at *Received*, *Under review*, *Awaiting advocate response*, *Response received*, *IHADR settlement (2 paid, 1 missed)* and *Referred*. Each person builds their portal against the stage they need, without waiting for upstream portals.
2. **Stay in your own folders.** Only touch someone else's folder with their OK.
3. **Separate MongoDB collections & indexes.** Each portal keeps its own Pydantic schemas and portal-owned collections in MongoDB Atlas (`ensure_indexes()` in core). No SQL migrations or schema lockups.
4. **AI-off fallback.** Every screen works with `AI_ENABLED=false`. AI arrives late without blocking UI.
5. **Shared fixture pack.** Cyprian commits `data/fixtures/hero_case/` on Day 1. Everyone tests against the same files.

## Timeline and checkpoints

| Phase | Benard | Moses | Cyprian |
| :--- | :--- | :--- | :--- |
| **Day 1–2 (core freeze)** | Core, app shell, seed, Docker | Mwananchi wireframes, Whisper prototype, i18n strings | Fixture pack, legal corpus, organiser questions (M0) |
| **Build phase 1** | Registry, Case Portrait, OCR, Reconciliation | Intake PWA, voice, mandate explainer, LSK track | Legal RAG + citation validator, Advocate Portal |
| **Checkpoint 1 (end of M3)** | Mwananchi → Workbench works live on real data | | |
| **Build phase 2** | Settlement, referral bundle, accountability | Oversight View, Gazette stats, audit verify screen | Letters, contradiction flags, benchmark |
| **Checkpoint 2 (end of M5)** | Full hero journey runs on a fresh seed | | |
| **M6–M7** | Security tests, integration, README | E2E + accessibility + low-end phone test | Measured results, pitch, demo video, submission |

## Never cut
Funds Reconciliation, cited legal answers with abstention, and the AI-off fallback.

**Cut order if time slips:** hash-chained audit (fall back to a plain table) → integrity flags → Gazette stats → conflict check → Advocate Portal (fall back to an officer uploading the response).

## Demo beats ownership
| Beat | Presenter |
| :--- | :--- |
| 1 Hook | Cyprian |
| 2 Intake (Kiswahili voice) | Moses |
| 3 Registry (LSK, conflict check) | Benard |
| 4 Counsel (Case Portrait, Reconciliation, legal answer) | Benard (legal answer: Cyprian) |
| 5 Advocate response | Cyprian |
| 6 Resolution (settlement default → referral) | Benard |
| 7 Trust 1: malicious PDF | Benard |
| 8 Trust 2: out-of-mandate + AI off | Moses |
| 9 Oversight + measured results | Moses → Cyprian |
