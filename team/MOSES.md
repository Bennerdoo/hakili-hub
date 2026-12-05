# Moses — Citizen Experience & Oversight Lead (~25%)

> Overview and shared rules: [README.md](README.md)

## Mission
Own the **front door** and the **control tower** of Hakili-hub, end to end:
1. **Mwananchi Portal:** a citizen like Amina files a complaint by Kiswahili voice note from a cheap phone, and it lands in the registry with audio, transcript and hashed evidence.
2. **Oversight View:** leadership sees blockers, case ages, charter clocks, one-click Gazette statistics and a verified audit chain.

## You own
| Area | Folders |
| :--- | :--- |
| Mwananchi Portal | `backend/app/portals/mwananchi/`, `frontends/mwananchi/` (standalone app on `:5174`) |
| Oversight View | `backend/app/portals/oversight/`, `frontends/oversight/` (standalone app on `:5175`) |
| Intake AI | `ai/asr/`, `ai/intake/` |
| UI consistency review | Review all portals against the shared UI kit before each checkpoint |

---

## Day 1–2 (while the core is being frozen)
- Mobile wireframes for the full intake flow and the Oversight dashboard.
- EN/SW i18n string files for the Mwananchi Portal (natural Kiswahili, not word-for-word translation).
- Whisper prototype: transcribe Cyprian's hero voice note and measure how it handles amounts like "laki nane na nusu".
- Draft the intake JSON schema (fields the complaint needs) and agree it with Benard.

---

## Part A — Mwananchi Portal (end to end)

### A1. PWA intake flow (mobile first)
1. Language choice (English / Kiswahili).
2. **Tell your story:** text box **or** voice note recorder (record / replay / re-record).
3. **Transcript review:** editable transcript; uncertain names, amounts and dates highlighted for the citizen to confirm or correct.
4. **Structured details:** complainant, advocate (name + admission number), amounts, dates, what happened, what outcome is sought. Pre-filled from the transcript.
5. **Evidence upload:** photos/PDFs (M-Pesa screenshots, receipts), with resumable uploads.
6. **Completeness checklist:** guides, **never blocks** submission.
7. **Optional accommodation need** (assisted contact, safe callback). Self-declared and **never used for ranking**.
8. **Full preview → confirm → reference number.**
- Drafts saved locally (IndexedDB) so a dropped network resumes safely.
- Works on a low-end Android phone over a throttled connection.

### A2. Voice pipeline (`ai/asr/` + `ai/voice/msingi.py`)
- Background job: audio stored via `add_evidence()` (original kept, hashed) → **MsingiAI Sauti ASR** (`msingi_voice.transcribe_audio()`) → transcript.
- Mark uncertain spans: low word confidence plus any amount, name, date, or Swahili number phrase (`laki`, `elfu`, `milioni`).
- Optional: measure WER across Kiswahili, English, and code-switched audio.
- Fallback: if MsingiAI is unconfigured, fails, or AI is off, the citizen types instead. No dead end.

### A3. Intake AI (`ai/intake/` + `IntakeVoiceSuperAgent`)
- **Intake Super Agent (`ai/super_agents/intake_agent.py`):** coordinates MsingiAI Sauti transcription + OpenAI/Gemini missing-field follow-up questions in the citizen's language.
- **AI-written complaint detector (shown in your portal):** when a long, essay-like complaint is pasted, condense it into a short list of factual claims and show them to the citizen on a **"Confirm your key facts"** step. Any legal citations are checked with Cyprian's `validate_citations()` library function; unsupported ones are marked in that step ("we could not find this law, it will not be relied on"). The confirmed claims and flags are saved with the case.
- Triage (categories for the officer) is **not** yours. Benard builds it inside the workbench, because the officer is the one who sees it.

### A4. Mandate explainer + advocate lookup
- If the complaint looks outside the mandate (e.g. about a judge), explain where else to go: Judiciary/JSC, police, NLAS, LSK. **Guide, never block**: the citizen can still submit, and an officer decides.
- **LSK lookup** via Benard's `LSKAdapter` (Simulated badge). Match on admission number; not found → route to the **unlicensed-practice track** with an explanation.

### A5. After submission
- Reference number screen.
- Simulated SMS/USSD/WhatsApp screens (Simulated badge). The message is **neutral**: "complaint received", no case details.
- **Public status page:** look up by reference number + phone, showing the plain-language public status and its history.

---

## Part B — Oversight View (end to end)

Read-only for `leadership` and `auditor` roles. **You build both the screens and every endpoint behind them** in `backend/app/portals/oversight/` (e.g. `/api/oversight/blockers`, `/clocks`, `/stats/quarterly`, `/audit/verify`), by querying core MongoDB collections read-only (`get_db()`) and calling core `verify_audit_chain()`. You don't wait on anyone for oversight APIs.

- **Blockers board:** every open case with owner, next action and blocker; highlight any missing (target: 100% complete).
- **Case ages and charter clocks:** 7 / 30 / 90-day targets, each labelled *service-charter target, not statutory limit*; overdue highlighted.
- **One-click quarterly statistics in Gazette format:** received, rejected, disposed, pending, by category. Totals must **exactly** match database counts (write a test). CSV/PDF export.
- **Audit chain verification screen:** calls `verify_audit_chain()`; green when intact, a red alert pointing to the first broken row when tampered.
- **Aggregate pattern indicators** (no advocate names, no leaderboards).
- **Five-division roadmap screen:** what's built, what's simulated, what's roadmap (for the pitch).

---

## Part C — Quality (M6)
- Playwright E2E for the intake flow and Oversight screens.
- Accessibility pass on all portals: keyboard navigation, contrast, screen-reader labels.
- Low-end phone + throttled network test; record intake time vs the paper-form baseline (target: 50% faster) and hand the result to Cyprian.
- UI consistency review across all four portals.

## Interfaces you use
| From | What |
| :--- | :--- |
| Benard (core only) | `create_case`, `add_evidence`, `LSKAdapter`, `NotifyAdapter`, read-only core MongoDB collections, `verify_audit_chain()`, UI kit |
| Cyprian | Hero voice note + receipts (fixtures), `validate_citations()`, judge complaint + AI-written complaint fixtures |

## What you provide
| To | What |
| :--- | :--- |
| Benard | New cases in *Received* with audio, transcript, evidence and the citizen-confirmed key facts |
| Cyprian | ASR WER and intake time measurement for the benchmark |

## Fallbacks while waiting
- Core not frozen yet → build screens against mock JSON from the agreed schema.
- Oversight data → your own endpoints over the stage-snapshot seed (every stage already exists).
- Citation validator not ready → show the condensed claims without the citation check.

## Definition of done
- [ ] Someone who has never seen the app files the hero complaint by **Kiswahili voice** and it lands in the registry with audio, transcript and hashed evidence.
- [ ] The same complaint works through the plain form with AI off.
- [ ] Uncertain amount is highlighted and corrected by the citizen.
- [ ] Judge complaint shows the mandate explainer; unlicensed advocate goes to the right track.
- [ ] Draft survives a network drop.
- [ ] Gazette stats match DB totals exactly; audit tamper shows a red alert.
- [ ] Accessibility + low-end phone pass done; WER and intake time measured.

## Demo beats you present
2 (Intake by Kiswahili voice), 8 (out-of-mandate + AI switched off), 9 (Oversight, first half).
