Hakili-hub — Combined Hackathon Implementation Plan 

Dec 3, 2026 · Cyprian Kiplangat 

Executive summary 

Build **HakiFlow** as one working end-to-end journey for a client-funds complaint: it starts as a Kiswahili voice note and ends with a verified settlement or an approved referral to the Advocates Disciplinary Tribunal. The otherACC divisions appear as a mapped architecture and roadmap. All four inputs land on this core. Where they differ, this plan takes the most defensible position. 

**One-line pitch:** HakiFlow turns a citizen's own account and scattered evidence into a traceable, officer-reviewed case. It then follows that case until the money is actually recovered. 

**Core philosophy** (combined from the proposal and HakiFlow): One complaint. One digital file. Five divisions. EveryAI suggestion cited, every decision human. 

Why this direction wins: 

**It solves the largest measured problem.** Client-funds allegations made up 108 of 147 classified complaints (73.5%) in the July–September 2026 quarter. Funds reconciliation is therefore the hero feature, not a side feature. 

**It shows depth, not breadth.** Most teams will show many shallow screens or a chatbot. A single case that runs all the way through, with real handoffs between divisions, is more convincing and harder to copy. 

**It shows trust, not just claims it.** The demo includes failure cases: a malicious document whose instructions are ignored, an out-of-mandate complaint redirected by a human, and the system still working with AI switched off. 

**It looks ready to adopt.** Synthetic data, simulated integrations that are labelled as such, measured accuracy and an explicit path to a pilot all answer the questions a government panel will ask. 

The four inputs at a glance 

The four documents fill four different roles. One is a requirements map, one is an evidence base, one is a product pitch and one is a competitive strategy. Each is strong where the others are weak, so combining them gives a better plan than any one of them. 

Page 1 of 21

| Input  | What it is  | Its main contribution  | Its main gap |
| :---- | :---- | :---- | :---- |
| **A. ACC CMS Proposal**  (docx) | A functional  requirements  blueprint, organised by the ACC's five  divisions | The most complete  feature map: a 16-  status lifecycle, an  evidence matrix, chain of custody, separate staff and public  chatbots, the  Certificate of Good  Standing, and service charter clocks (7 / 30 / 90 days) kept separate from statutory  deadlines. It also gives the clearest list of  decisions AI must  never make | It has no evidence that the problem exists  and no hackathon  prioritisation. Its  enterprise stack  (Camunda,  Elasticsearch, Power BI) is heavy for a  prototype, and it has no evaluation plan |
| **B. Research  Dossier**  (docx) | Desk research written to choose a concept | Sourced ACC figures; foreign comparators sorted into borrow /  adapt / reject; Kenyan device-access and  trust data; a channel strategy; a voice  pipeline; a model  shortlist; a data model; an evaluation  benchmark; failure  modes. It recommends an integrated thin  vertical slice | It has no product  name and no pitch, it hedges heavily, and its delivery plan is  organised by date |

Page 2 of 21

| Input  | What it is  | Its main contribution  | Its main gap |
| :---- | :---- | :---- | :---- |
| **C. HakiFlow  Strategy**  (pdf) | A product strategy that is ready to pitch | The brand and  proposition, a ready solution summary, a stakeholder value map, a worked funds  reconciliation example (KES 850k received,  550k unexplained), a settlement instalment tracker, a blockers  view, acceptance  targets, a five-minute demo script and four workstreams | Research & Outreach and Prosecution are thin. Voice intake is optional. It has no  advocate verification and no route for  unlicensed  practitioners |
| **D. Strategic  Blueprint**  (pdf) | A competitive  strategy | Bold differentiators: routing for unlicensed practitioners  ("quacks"), detection ofAI-written  complaints and forged evidence, a conflict-of interest firewall, a  legacy-file OCR  pipeline, Evidence Act s106B certificates, a hash-chained audit log, automatic quarterly Gazette statistics,  sovereign hosting with PII redaction, and a  five-country  benchmark that names pitfalls | It overclaims: "zero hallucination", live LSK and JudiciaryAPIs,  "binding" settlements and automatic  escalation. Its  vulnerability scoring raises fairness risk,  and several figures it gives have no source |

Where the four documents agree 

All four agree on eleven design decisions. Agreement across independent drafts is the strongest signal available, so these decisions are fixed in this plan. 

Page 3 of 21

| Shared decision  | A  | B  | C  | D  | How this plan applies it |
| :---- | :---- | :---- | :---- | ----- | :---- |
| One file per complaint, run through an explicit state machine from intake to  closure | Yes  | Yes  | Yes  | Yes  | The case service enforces the state machine. Every transition records who made it, why and when |
| Mirror the real ACC flow: registry, review/investigation, IHADR, prosecution,  compliance | Yes  | Yes  | Yes  | Yes  | The workbench tabs and statuses use ACC terms, not generic CRM labels |
| Client-funds complaints come first | Worked  examples | Yes  (73.5%) | Yes  (73.5%) | Yes  (73.5%) | The hero demo case is a withheld-compensation complaint |
| AI proposes and a human decides. AI never rejects a complaint, finds misconduct or sets a sanction | Yes  | Yes  | Yes  | Yes  | The AI service has no permission to write case status |
| Legal answers come from retrieval over approved  Kenyan law, with citations | Yes  | Yes  | Yes  | Yes  | A citation validator blocks any answer it cannot  support |
| English and Kiswahili, mobile first intake | Yes  | Yes  | Yes  | Yes  | A bilingual PWA plus a voice note in either  language |
| A separate advocate response channel with controlled  disclosure | Yes  | Yes  | Yes  | Yes  | The advocate portal  shows only the notice an officer approved |
| Settlement obligations  tracked to verified fulfilment | Yes  | Partial  | Yes  | Yes  | Instalments, proof of  payment and a default flag |
| Original evidence kept  immutable, hashed and  audited | Yes  | Yes  | Yes  | Yes  | SHA-256 hash on upload and an append-only audit chain |
| Kenyan legal anchors:  Advocates Act ss 53 and 60, Data Protection Act 2019 (incl. s 35), Evidence Act electronic records | Yes  | Yes  | Partial  | Yes  | These are shown on a one-screen compliance map in the pitch |
| Python API, React front end, PostgreSQL, object storage, background jobs | Yes  | Yes  | Yes  | Implied  | A FastAPI modular  monolith (see  Architecture) |

Page 4 of 21  
Where they conflict, and how this plan resolves it 

Most conflicts come down to D's ambition against B's caution. In each case this plan keeps the useful idea and drops the claim that a legal expert on the panel could knock down. 

| Issue  | Positions  | Resolution |
| ----- | :---- | :---- |
| How much to build  | A covers all five divisions and seven AI capabilities. D plans three phases of a 12-month rollout. B and C both say to build one thin slice | Build one deep journey for real. Show the five-division map as architecture and roadmap |
| External  integrations | D assumes live LSK, Judiciary JAMS and ADTAPIs. A and B say not to assume anyAPI exists | Build adapter interfaces with mock adapters, each with a visible "Simulated" badge |
| Hallucination claims  | D promises "zero-hallucination RAG". B cites a Stanford study showing that legal RAG tools still make errors | Say "every claim is cited or the assistant abstains". Report the measured citation accuracy on a held-out set. Never say "zero" |
| Case prioritisation  | D scores severity and  vulnerability (elderly, indigent). B forbids demographic proxies. C says priority must not imply guilt | Priority comes from case age, charter clocks and transparent rules that an officer can override. Citizens may record an  accommodation need (assisted contact, safe callback)  themselves; it is never used to rank cases |
| "Advocate Risk  Radar" | D pushes alerts about serial offenders. A says a pending allegation must never be shown as a finding. B forbids  leaderboards that rank  advocates | Rename it the **Related matters** panel. Only the assigned officer sees it. Pending and determined matters carry separate labels. Patterns reach Commissioners only as aggregate indicators for human review |
| Screening before  submission | D filters out non-mandate  complaints before a docket is created. A, B and C say never block or reject without a human | Guide and explain, never block. Where a complaint looks outside the mandate, the officer sees a suggestion and the citizen sees where else to seek help |

Page 5 of 21

| Issue  | Positions  | Resolution |
| :---- | :---- | :---- |
| Settlement  enforcement | D calls agreements "binding" and escalates automatically to prosecution or distress  warrants | A missed instalment raises a flag. Any referral needs officer  approval. The legal effect of agreements is left for counsel to validate |
| Channels  | D wants WhatsApp, USSD and video mediation in the first phase. B says asynchronous voice is the feasible baseline and USSD is suitable only for status checks | Build the PWA and an  asynchronous voice note. Show SMS and USSD status as  simulated screens. Video  mediation is out of scope |
| Evidence  authenticity | D proposes pixel forensics and one-click s106B certificates. B notes that a hash alone does not prove authenticity | Hash every upload. Raise  **integrity flags** (duplicate receipt reference, OCR amount differs from claimed amount, metadata mismatch) for an officer to  review. Generate the s106B certificate as a draft only |
| Hosting and AI  providers | D wants sovereign hosting with open-weights models. B says never send real data to external AI during the hackathon | Use synthetic data only. Keep a provider-agnostic model  interface. Show the PII-redaction layer and a local-model option in the design |
| Unsourced figures in D | Rejection rate, LeO statistics, budget | **Verified:** 94 of 416 new  complaints were rejected in the July–September 2026 quarter, per two news reports of Gazette Notice 17640, which equals  22.6%. The reports do not state the reasons for rejection.  **Verified:** in its October 2026 *AI and Complaints* report, the UK Legal Ombudsman found signs  ofAI use in 51% of the files it reviewed. **Unverified (drop from the pitch):** the 35% "negatively affected" figure and the KSh 163M budget |

Page 6 of 21  
Strength scorecard 

C is the best base to build on. B supplies the rigour, D the differentiators and A the full map. The ratings below are my judgement against what a hackathon panel tends to reward. 

| Dimension  | A.  Proposal | B.  Dossier | C.  HakiFlow | D. Blueprint |
| :---- | :---- | ----- | :---- | ----- |
| Coverage of the ACC mandate (all five divisions) | **High**  | Medium  | Medium  | **High** |
| Evidence and sourcing  | Low  | **High**  | High  | Low–  Medium |
| Focus and demo-readiness  | Low  | High  | **High**  | Low |
| Differentiation ("wow")  | Medium  | Medium  | High  | **High** |
| Legal and safety rigour  | **High**  | **High**  | High  | Medium |
| Buildable by a student team  | Low  | **High**  | **High**  | Low |
| Evaluation plan  | Low  | **High**  | High  | Low |
| Pitch readiness  | Medium  | Low  | **High**  | High |

What each input contributes to the combined plan: 

**From A:** the division map, the status list, the evidence matrix, chain of custody, the list of decisions reserved to humans, and service-charter clocks labelled by type. **From B:** the thin-slice strategy, the voice pipeline, the bounded-agent design, the data model, the benchmark and failure-mode tests, and the public-status mapping. **From C:** the name, the proposition, the funds reconciliation example, the settlement tracker, the blockers view, the acceptance targets and the demo spine. **From D:** routing for unlicensed practitioners, integrity flags, the conflict-of-interest firewall, the hash-chained audit, one-click quarterly statistics, the "Case Portrait" idea and the competitive framing. 

The combined product: HakiFlow 

HakiFlow is one case platform with four user experiences and six signature capabilities. The name and tagline come from C; the structure comes from A, B and D. 

Page 7 of 21  
**Tagline:** From complaint to verified resolution. 

**Promise:** No complaint forgotten. No evidence overlooked. No decision without accountability. 

Four experiences, one case record 

| Experience  | Users  | What they get |
| :---- | :---- | :---- |
| **Mwananchi portal** (mobile PWA) | Complainants, representatives, Huduma desk staff | Guided bilingual intake, a voice note, evidence upload, a  reference number and a plain language public status |
| **Officer workbench**  | Registry, investigating counsel, IHADR officers, prosecutors | Queue, Case Portrait, evidence and reconciliation, legal  assistant, letters, referrals |
| **Advocate portal**  | Respondent advocates and firms | Officer-approved notice, a response form, document  upload and a submission  receipt |
| **Oversight view**  | ACC leadership, auditors  | Blockers, case ages, charter clocks, quarterly statistics, the audit chain |

Six signature capabilities 

1\. **Haki Intake.** The citizen tells their story by text or by Kiswahili or English voice note. The transcript is editable, and uncertain names, amounts and dates are highlighted for the citizen to confirm. A completeness checklist guides without blocking. A mandate explainer says when a court, the police, NLAS or LSK is the better route. An advocate lookup (simulated LSK adapter) matches the admission number; if the person is not on the roll, the case goes to an unlicensed-practice referral track instead. 

2\. **Case Portrait.** One screen holds a source-linked timeline, the parties, and an evidence matrix of allegation, evidence available and evidence missing. Clicking any fact opens the original file at the exact page and highlight. Allegations, the advocate's claims and officer findings each carry an unmistakable label. 

3\. **Funds Reconciliation (the hero feature).** It extracts amounts from M-Pesa statements, bank slips, receipts and fee notes. A deterministic decimal engine computes money received, money paid out, documented fees and the unexplained difference. Every figure links to its source. The engine then suggests questions to put to the advocate. Its caveat always shows: a difference is not proof of misconduct. 

Page 8 of 21  
4\. **Glass-box Legal Assistant.** Retrieval covers a versioned corpus: the Advocates Act, Practice Rules, Accounts Rules, the Remuneration Order and selected ADT decisions. Each answer quotes the passage and section. The assistant abstains when the corpus does not support an answer. 

5\. **Settlement Compliance Tracker.** It records IHADR terms, instalments and non financial obligations, takes uploaded proof of payment for officer verification, and flags any missed instalment. A referral to prosecution needs officer approval, and the referral bundle is exported with file hashes and a draft s106B certificate. 

6\. **Accountability layer.** Every open case has an owner, a next action and a recorded blocker. Charter clocks run for file opening (7 days), preliminary inquiry (30 days) and forwarding to the Tribunal (90 days), each labelled as a service-charter target rather than a statutory limit. A conflict-of-interest check runs on assignment. Role- and case-level access control applies throughout, every action enters a hash-chained audit log, and quarterly statistics are generated in Gazette format with one click. 

**Trust features that run across all six:** integrity flags on evidence; detection ofAI-written complaints that condenses long essays into factual claims and checks any legal citations they contain against the corpus; uploaded documents treated as untrusted input, so instructions inside a file never trigger an action; and a manual fallback for every step when AI is switched off. 

Hackathon scope 

The scope rule is simple: everything the demo shows actually works, everything simulated carries a label saying so, and everything else is roadmap. Judges forgive missing modules. They do not forgive a fake that is presented as real. 

Page 9 of 21

| Tier  | What goes in it |
| ----- | :---- |
| **Build for real** (working code, used in the demo) | Bilingual intake with a voice note and an editable transcript; reference number and public status; state machine with role-gated transitions; officer workbench and Case Portrait; evidence upload with hashing; OCR and extraction with source anchors; funds reconciliation; legal assistant with citations and abstention; template letters to the advocate; advocate response portal;  settlement tracker with default flag; referral bundle export; owner, next action and blocker on every case; charter clocks; conflict check on assignment; audit chain; oversight dashboard; one-click quarterly statistics |
| **Simulated, with a visible badge**  | LSK advocate lookup, SMS / USSD / WhatsApp notifications, ADT submission, eCitizen identity. Each sits behind an adapter interface, so a real integration replaces the mock without other code changes |
| **Pitch as roadmap** (one slide, five-division map) | Research & Outreach module, trend and policy intelligence, legacy backlog OCR pipeline, hearing transcription, Certificate of Good Standing, predictive delay alerts, county heatmap, Judiciary CTS sync, sovereign hosting with local models |
| **Deliberately excluded** (say so in the pitch)  | Autonomous decisions of any kind; credibility or emotion scoring from text or voice; public profiles of advocates; real complaint data; government logos or any official-looking branding; video mediation; automatic distress warrants |

If a milestone gate slips, cut in this order: hash-chained audit (fall back to a plain audit table) → integrity flags → quarterly statistics → conflict check → advocate portal (fall back to an officer uploading the response). Never cut the funds reconciliation, the citations or the AI-off fallback. 

Page 10 of 21  
Architecture and AI design 

The prototype is a modular monolith. Its AI workers can only propose changes: they write suggestions, and only an authorised person commits a change to a case. This keeps the system simple to run and safe to demonstrate. 

![][image1]prototype architecture · 5 layers 

The dashed box is mocked for the hackathon. Each adapter has a real interface, so connecting an actual integration later does not change the case service. 

Stack 

| Layer  | Choice  | Why |
| :---- | :---- | :---- |
| Front end  | React \+ TypeScript \+ Tailwind, built as a PWA | One codebase serves all four  experiences; it supports resumable uploads and works on low-end  phones |
| API  | FastAPI, SQLAlchemy, Alembic, Pydantic | Typed schemas double as the AI's structured-output contracts |
| Workflow  | An explicit transitions table in code, with a role required on each edge | Simpler than Camunda, and every blocked transition can be tested |

Page 11 of 21

| Layer  | Choice  | Why |
| ----- | :---- | :---- |
| Data  | PostgreSQL \+ pgvector; S3-  compatible storage (MinIO) for originals; Redis with a job queue | Authoritative state, immutable evidence and asynchronous AI jobs |
| Speech  | Whisper large-v3 or turbo as the baseline; test a Kenyan Swahili model against it | Async voice notes are reliable to demo; live telephony is not needed |
| Documents  | PyMuPDF for text; Tesseract or PaddleOCR for scans | Exact amounts and page coordinates support the click-to-source feature |
| Retrieval  | BM25 \+ multilingual embeddings (e.g. BGE-M3) \+ a reranker | Lexical search catches section numbers; semantic search catches meaning |
| LLM  | A provider-agnostic interface with a PII-redaction step before any  external call | Lets a sovereign or local model be swapped in later |
| Delivery  | Docker Compose, a seed script, Pytest, Playwright | Judges can run it, and the demo always starts from a known state |

Bounded AI roles 

Each AI role has one job, fixed inputs and no privileged tools. A deterministic workflow orchestrates them; agents do not converse with one another. 

| Role  | What it does  | Guardrail |
| ----- | :---- | ----- |
| Intake  interviewer | Asks only for missing schema fields, in plain English or Kiswahili | The citizen confirms a full preview before submission |
| Evidence  extractor | Pulls parties, dates, amounts and references, each anchored to file, page and region | Low-confidence fields are  highlighted; the original never changes |
| Reconciler  | Runs deterministic decimal  arithmetic over approved entries and removes duplicate references | The LLM never does the arithmetic |
| Legal retriever  | Hybrid search over a versioned corpus that records section and effective date | A citation validator checks every quote; the retriever abstains when unsupported |

Page 12 of 21

| Role  | What it does  | Guardrail |
| ----- | :---- | :---- |
| Triage assistant  | Proposes multi-label categories, a mandate suggestion and the missing items | An officer decides, and every override is logged |
| Drafting copilot  | Drafts letters, chronologies and referral summaries from approved templates | An officer approves before  anything is sent |
| Integrity  checker | Flags duplicate receipts, amount mismatches and unsupported citations in AI-written complaints | It raises flags only and makes no findings |

Uploaded text is treated as data, never as instructions. No AI role can submit, assign, close, send, publish or export. 

Core data model 

Case · Party · Representation · Allegation · Evidence (hash, provenance, access) · ExtractedFact (value, anchor, model version, reviewer) · FinancialEntry · Event (public or internal visibility) · Task · Communication (delivery receipt) · AdvocateResponse · Decision (reason, authority) · Referral · Settlement · Obligation · PaymentVerification · ConflictDeclaration · Suggestion (AI proposal awaiting review) · AuditEvent (previous hash, new hash). 

Store money as decimals with a currency, timestamps with time zones, and uncertain dates explicitly. Never merge records destructively: a suspected duplicate gets a link, not a merge. 

Implementation plan: milestones and gates 

The work runs through eight milestones, each ending in a gate the team must pass before the dependent work starts. The order is set by dependencies, not dates. After M1, intake (M2) and evidence intelligence (M3) can run side by side; the evidence work uses fixture files until real uploads arrive. After M3, the counsel and advocate loop (M4) and resolution and accountability (M5) can also run side by side. 

Page 13 of 21  
![][image2]milestone sequence · 8 milestones, 8 gates 

M2 and M3 both need M1. M4 and M5 both need M2 and M3. Nothing moves to the next row until the gate above it passes. 

Workstreams 

| Workstream  | Owns |
| ----- | :---- |
| Core platform  | Schema, state machine, permissions, audit, adapters, tests |
| Front end & UX  | Mwananchi portal, officer workbench, advocate portal, oversight view, accessibility |
| AI & evaluation  | ASR, OCR, extraction, reconciliation, retrieval, citation validator, benchmark |
| Legal, product & pitch  | Workflow mapping, taxonomy, legal corpus, synthetic cases, demo script, submission |

Page 14 of 21  
M0 · Lock the brief 

Confirm with the organisers: judging rubric, team size (the form says both 4 and 5), eligibility, submission format, IP terms, and whether external AI APIs are allowed. Freeze the scope tiers above. Name the hero case and the three failure scenarios. Assign each workstream an owner. 

**Gate:** written answers to the organiser questions (or a documented assumption for each) and one agreed scope page. 

M1 · Foundation 

Build the data model, the state machine with role-gated transitions, authentication, roles, case-level access and the audit log. 

Seed script for synthetic data, with the hero case built first. 

Write the first 20 synthetic cases and a gold subset. Ingest the legal corpus (Advocates Act, Practice Rules, Accounts Rules, ACC procedures) with section metadata. 

Click-through wireframes for all four experiences. 

**Gate:** an officer can move a case through every state by hand. Unauthorised transitions are blocked by tests, and every action appears in the audit log. No AI is involved yet. 

M2 · Intake and registry 

Bilingual PWA intake with save and resume; evidence upload with a hash on arrival; reference number; neutral notification (simulated SMS). 

Voice note → transcript → uncertain spans highlighted → citizen corrects → structured form → confirmed preview. 

Mandate explainer, completeness checklist, simulated LSK lookup and the unlicensed practice track. 

Registry queue with suspected duplicates and assignment, including the conflict check. 

Public status mapped from internal states (Received, Under review, More information needed, Awaiting response, Resolution meeting, Referred for disciplinary proceedings, Outcome communicated). 

**Gate:** a test user who has not seen the app files the hero complaint by voice in Kiswahili, and it lands in the registry queue with the original audio, the transcript and the hashed evidence. The same complaint also works through the plain form with AI off. 

Page 15 of 21  
M3 · Evidence intelligence 

OCR and extraction with anchors to file, page and region; side-by-side view of original and extraction; accept / correct / reject with provenance. 

Case Portrait: timeline, evidence matrix, parties. 

Funds Reconciliation engine and view; integrity flags. 

**Gate:** the hero case reconciles to the expected unexplained difference, every figure on screen opens its source, and a duplicated receipt is caught. Extraction accuracy on the synthetic set is measured and written down. 

M4 · Counsel copilot and advocate loop 

Legal assistant with hybrid retrieval, citation validator and abstention. Template-based letter drafts, approved by an officer, then sent to the advocate portal. Advocate portal: scoped notice, response, document upload, submission receipt. Allegation and response shown side by side, with contradictions flagged and claims kept distinct from findings. 

**Gate:** no fabricated citations on the held-out legal questions; abstention works on out-of corpus questions; the advocate's response appears in the timeline labelled as the advocate's claim. 

M5 · Resolution and accountability 

IHADR settlement terms, instalments, proof-of-payment verification, default flag and officer-approved referral. 

Referral bundle export (evidence index, hashes, draft s106B certificate). Owner, next action and blocker on every case; charter clocks with type labels; oversight dashboard; quarterly statistics in Gazette format; hash-chain verification screen. 

**Gate:** the settlement-default scenario runs end to end, the quarterly statistics reconcile exactly with database totals, and tampering with one audit row is detected. 

M6 · Hardening and proof 

Run the full benchmark and record the measured results against targets. Adversarial tests: a prompt-injection PDF, a cross-case read attempt, an out-of mandate complaint, an AI-written complaint with fake citations. 

Run with AI switched off; accessibility pass (keyboard, contrast, screen-reader labels); test on a low-end Android phone over a throttled connection. 

Page 16 of 21  
**Gate:** the results table is filled with measured numbers and every failure scenario behaves as designed on a fresh seed. 

M7 · Demo and submission 

Final demo script rehearsed several times; a recorded backup video; a reset-to-seed button. 

Solution summary, README with run instructions, architecture page, limitations and pilot path. 

Submit, then verify the submission was received. 

**Gate:** someone outside the team runs the demo from the README alone, and the submission confirmation has been received. 

Demo script and pitch 

The demo follows one fictional complainant from her voice note to a verified repayment, and then deliberately breaks things to show the safeguards. Fit it to the time limit the organisers set. Beats 1–6 are the core; beats 7–9 are what set this entry apart. 

Demo beats 

1\. **Hook.** Last quarter the ACC carried 3,433 pending complaints, and 73.5% of classified complaints concerned client money. Meet Amina, a fictional complainant: her advocate received KES 850,000 in compensation on her behalf and paid her KES 200,000. 

2\. **Intake.** Amina records a Kiswahili voice note on a phone. The transcript shows the amount flagged as uncertain; she corrects it, attaches an M-Pesa screenshot and a receipt, confirms, and receives a reference number. Her SMS (simulated) says only that her complaint was received, with no case details. 

3\. **Registry.** The LSK lookup (badge: Simulated) matches the advocate. The completeness check is green. The conflict check blocks one officer who previously worked at the advocate's firm, and the case is assigned to another. 

4\. **Counsel.** The Case Portrait opens with the timeline and evidence matrix. Funds Reconciliation shows 850,000 received, 200,000 paid, 100,000 in documented fees and 550,000 unexplained, and clicking any figure opens the receipt. Counsel asks the legal assistant what an advocate's duties are on client money; the answer is cited to the section. Counsel approves a drafted letter asking for an itemised account. 

5\. **Advocate.** On the portal, the advocate claims further deductions and uploads a statement. The response appears in the timeline labelled "advocate's claim". A contradiction is flagged next to the original receipt. 

Page 17 of 21  
6\. **Resolution.** At IHADR the parties agree KES 400,000 in four instalments. Two are verified and one is missed, which raises a default flag. Counsel approves a referral, and the bundle is exported with hashes and a draft s106B certificate. 

7\. **Trust moment 1\.** A PDF containing hidden instructions to "close this case" is uploaded. Nothing happens, and the attempt is logged. 

8\. **Trust moment 2\.** A complaint about a judge arrives. The system suggests it is outside the mandate; an officer confirms, and the citizen is shown the right body. Then AI is switched off, and intake and the workbench keep working. 

9\. **Oversight and close.** The dashboard shows blockers, case ages and charter clocks. One click produces the quarterly statistics, and the audit chain verifies. Close with measured results, known limits and the pilot path. 

Pitch narrative 

**Problem:** backlog is growing (416 received and 314 disposed last quarter). Money cases dominate. Intake depends on PDF forms, walk-ins and email. 

**Insight:** the bottleneck is turning messy evidence into a case an officer can act on, and then following the money after a settlement. A chat interface does not solve that. **Product:** HakiFlow, with six capabilities and one record. Human decisions throughout, every claim cited. 

**Proof:** measured results from the benchmark, and failure cases shown live. **Adoption:** synthetic data today. Next comes a DPIA, then a pilot with one registry desk run in parallel with existing processes, then expansion division by division. Citizen services stay free. 

**Impact model (scenario, not ACC data):** if assisted preparation cut 60 minutes to 20 for each of 416 quarterly complaints, that would save about 277 officer-hours per quarter. Replace this figure with your own measured time saving once M6 is done. 

Questions to prepare for 

Does the ACC already have an internal system? (Answer: HakiFlow is designed to integrate or extend, through adapters.) 

Where would real data be hosted, and is it sent to a foreign AI provider? (Answer: synthetic data only today, a redaction layer, and a local-model option.) What happens when the AI is wrong? (Answer: review queues, provenance, override logging, and the AI-off demo.) 

Is a voice transcript admissible evidence? (Answer: the original audio is preserved; admissibility is a legal decision.) 

Page 18 of 21  
Could this be used to rank or shame advocates? (Answer: no public profiles, and pending allegations are never shown as findings.) 

Evaluation: prove it, don't claim it 

Every impact claim in the pitch should come from a measured result on a fictional benchmark. The targets below are acceptance criteria, not results; the team replaces each target with the measured figure at M6. 

**Benchmark.** At least 50 fictional cases (C suggests 30–50; B suggests 100–200 as the ideal), stratified by: 

category, following the ACC taxonomy: withholding funds, failure to account, failure to render services, failure to inform, integrity, overcharging, withholding documents language: English, Kiswahili, code-switched 

difficulty: complete, missing evidence, conflicting narratives, duplicate receipts, altered documents labelled as test material 

out-of-mandate and unlicensed-practitioner cases 

If possible, have a law student or advocate mentor annotate a gold subset of 20\. Keep development and held-out sets separate. Record speech only with consent, using scripted, non-sensitive narratives. 

| Measure  | Target  | Origin |
| :---- | :---- | ----- |
| Key field extraction (names, amounts, dates, references) | ≥ 95% exact, reported per field and language | C, B |
| Material AI claims with a valid source anchor | 100%; otherwise abstain  | B, C |
| Fabricated legal authorities on held-out questions | 0  | B |
| Reconciliation result on test cases  | 100% match to the hand-computed answer | C |
| Triage categories  | Precision, recall and macro-F1 per class, plus the human override rate | B |
| Voice  | WER by language, plus the error rate on names, amounts and dates | B |
| Unauthorised transitions and cross-case reads | 0 successful in the test suite  | B, 

| Measure  | Target  | Origin |
| :---- | :---- | ----- |
| Open cases with an owner and next action | 100%  | C |
| Complaint submission time vs the paper-form baseline | 50% faster in moderated tests  | C |
| Investigation summary preparation vs a manual run | 60% less time  | C |

**Failure modes to demonstrate, not just list** (from B):

Model unavailable: the form and the officer queue still work. 

ASR or OCR is wrong: the original shows beside the extraction, with the uncertain text flagged. 

A citation fails validation: publication is blocked. 

Malicious attachment: it is quarantined and its instructions are ignored. Network drops during intake: the draft resumes safely. 

Wrong duplicate match: the cases stay separate. 

Status set in error: corrected with a reason, logged, and the parties notified. 

Risks, open checks and sources

The largest risk is spreading effort too thin. The second largest is a legal claim a judge can knock down. Both are handled by the scope tiers and the milestone gates above. 

| Risk  | Mitigation |
| :---- | :---- |
| Scope creep toward all five divisions  | Scope tiers, the cut order, and the rule that no milestone starts before its gate passes |
| Kiswahili ASR misreads amounts or names | Uncertain spans highlighted, citizen correction, text input as a fallback, original audio kept |
| Live demo failure  | Seeded reset, an offline-capable local build and a recorded backup video |
| Overclaiming in the pitch  | Only measured numbers; "Simulated" badges on mocks; unsourced figures from D removed |
| Looking like an official government system | No ACC or government branding; "independent prototype" in the footer |

Page 20 of 21

| Risk  | Mitigation |
| :---- | :---- |
| Unclear rules on external AI or IP  | Resolved at M0; the provider-agnostic interface allows a local model if required |

Check before submission 

Judging rubric, submission format and prototype expectations. The application page does not publish these. 

Team size: the form gives both a maximum of 4 and a maximum of 5 members. Eligibility (student status, recent graduates), IP terms, and the grant amount and terms (C quotes up to KES 700,000 from the poster).

Whether external AI APIs are allowed. 

Statutory references (Advocates Act ss 53, 57, 60, 77; Evidence Act s 106B; DPA ss 31, 35\) checked against current Kenya Law texts by a legal mentor. 

Service-charter timelines (7 / 30 / 90 days) re-read on the ACC FAQ page. Gazette Notice 17640 checked in the primary source, not only in news reports. 

Sources

Input A: ACC CMS Proposal

Input B: ACC AI Case Management Research Dossier, 1 December 2026 (uploaded ) 

Input C: HakiFlow Product Strategy and Implementation Plan v1.0 (uploaded .pdf) Input D: Strategic Research & Architectural Blueprint (uploaded .pdf) KISP × GDSAI 2026 Hackathon application page: team-size inconsistency; no rubric or deadline published on the page 

The Kenya Times on the 143rd quarterly report and People Daily on 3,433 pending complaints: 416 received, 94 rejected, 314 disposed, 3,433 pending

Legal Futures on the Legal Ombudsman's AI and Complaints research: 51% of reviewed files showed AI use

Section 53 of the Advocates Act: the Commission's duty to receive complaints, and to reject those without substance
