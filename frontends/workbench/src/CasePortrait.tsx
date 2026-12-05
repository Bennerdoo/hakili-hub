import React, { useEffect, useState } from "react";
import { LegalAssistantPanel, LetterPanel } from "@hakili/legal-widgets";
import {
  apiFetch,
  CharterClock,
  CharterClockBadge,
  ClaimLabel,
  fetchAuthorizedBlobUrl,
  SimulatedBadge,
  StatusTag,
  useAuth,
} from "@hakili/shared";
import { DocumentViewer } from "./DocumentViewer";

interface CasePortraitPayload {
  case: {
    id: string;
    reference_no: string;
    title: string;
    summary: string;
    status: string;
    public_status: string;
    category: string;
    is_unlicensed_track: boolean;
    out_of_mandate_reason: string | null;
    claimed_amount: string;
    owner_id: string | null;
    owner_name: string | null;
    next_action: string;
    blocker: string;
    clocks: CharterClock[];
    parties: {
      id: string;
      role: string;
      name: string;
      admission_no: string | null;
      firm_name: string | null;
      is_lsk_verified: boolean | null;
    }[];
  };
  allowed_next_statuses: { to_status: string; public_status: string; requires_reason: boolean }[];
  evidence_matrix: {
    allegation: string;
    category: string;
    claimed_amount: string | null;
    evidence_available: string[];
    evidence_missing: string[];
  }[];
  evidence: {
    id: string;
    filename: string;
    mime_type: string;
    sha256: string;
    size_bytes: number;
    source: string;
    quarantined: boolean;
    quarantine_reason: string | null;
    page_count: number;
    created_at: string;
  }[];
  extracted_facts: {
    id: string;
    evidence_id: string;
    fact_type: string;
    label: string;
    value: string;
    amount_decimal: string | null;
    page: number;
    bbox: number[];
    confidence: number;
    model_version: string;
    review_status: string;
  }[];
  reconciliation: {
    currency: string;
    received: string;
    paid_to_client: string;
    documented_fees: string;
    unexplained_difference: string;
    deduplicated_references: string[];
    entries: {
      id: string;
      entry_type: string;
      amount: string;
      reference_code: string | null;
      description: string;
      evidence_id: string | null;
      page: number;
      bbox: number[];
    }[];
    suggested_questions: string[];
    caveat: string;
  };
  events: {
    id: string;
    kind: string;
    claim_label: string;
    summary: string;
    actor_role: string;
    created_at: string;
  }[];
  suggestions: {
    id: string;
    kind: string;
    payload: Record<string, unknown>;
    source: string;
    status: string;
    decision_note: string | null;
  }[];
  conflicts: {
    id: string;
    officer_id: string;
    conflict_detected: boolean;
    reason: string;
    outcome: string;
    declared_at: string;
  }[];
  settlement: {
    id: string;
    total_agreed: string;
    terms_summary: string;
    non_financial_terms: string | null;
    status: string;
    obligations: {
      id: string;
      sequence_no: number;
      amount_due: string | null;
      description: string;
      due_at: string;
      status: string;
    }[];
  } | null;
  referrals: {
    id: string;
    target_body: string;
    chronology_draft: string;
    summary_draft: string;
    s106b_draft: string;
    bundle_sha256: string | null;
    has_bundle: boolean;
    adt_receipt: Record<string, unknown>;
    approved_at: string | null;
  }[];
}

interface RelatedMattersPayload {
  officer_only_notice: string;
  pending_matters: { case_id: string; reference_no: string; title: string; status: string; matter_label: string }[];
  determined_matters: { case_id: string; reference_no: string; title: string; status: string; matter_label: string }[];
}

type TabKey = "overview" | "evidence" | "reconciliation" | "settlement";

export function CasePortrait({ caseId, onBack }: { caseId: string; onBack: () => void }) {
  const { aiEnabled } = useAuth();
  const [tab, setTab] = useState<TabKey>("overview");
  const [data, setData] = useState<CasePortraitPayload | null>(null);
  const [related, setRelated] = useState<RelatedMattersPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [nextAction, setNextAction] = useState("");
  const [blocker, setBlocker] = useState("");
  const [toStatus, setToStatus] = useState("");
  const [transReason, setTransReason] = useState("");

  const [viewerTarget, setViewerTarget] = useState<{
    evidenceId: string;
    filename: string;
    page: number;
    pageCount: number;
    bbox: number[] | null;
    label: string;
  } | null>(null);

  const [manualType, setManualType] = useState("received");
  const [manualAmount, setManualAmount] = useState("");
  const [manualRef, setManualRef] = useState("");
  const [manualDesc, setManualDesc] = useState("");

  const [chronologyDraft, setChronologyDraft] = useState("");
  const [summaryDraft, setSummaryDraft] = useState("");
  const [s106bDraft, setS106bDraft] = useState("");

  const [audioUrls, setAudioUrls] = useState<Record<string, string>>({});
  const [settleTotal, setSettleTotal] = useState("400000.00");
  const [settleTerms, setSettleTerms] = useState("KES 400,000 payable in equal monthly instalments.");
  const [settleNonFin, setSettleNonFin] = useState("Advocate to deliver certified copy of client file.");
  const [settleCount, setSettleCount] = useState(4);

  const load = async () => {
    setError(null);
    try {
      const [portrait, rel] = await Promise.all([
        apiFetch<CasePortraitPayload>(`/api/workbench/cases/${caseId}`),
        apiFetch<RelatedMattersPayload>(`/api/workbench/cases/${caseId}/related-matters`),
      ]);
      setData(portrait);
      setRelated(rel);
      setNextAction(portrait.case.next_action);
      setBlocker(portrait.case.blocker);
      if (portrait.allowed_next_statuses.length > 0) {
        setToStatus(portrait.allowed_next_statuses[0].to_status);
      }
      if (!viewerTarget && portrait.evidence.length > 0) {
        const firstClean = portrait.evidence.find((e) => !e.quarantined) || portrait.evidence[0];
        setViewerTarget({
          evidenceId: firstClean.id,
          filename: firstClean.filename,
          page: 1,
          pageCount: firstClean.page_count,
          bbox: null,
          label: "Document preview",
        });
      }
      if (portrait.referrals.length > 0) {
        setChronologyDraft(portrait.referrals[0].chronology_draft);
        setSummaryDraft(portrait.referrals[0].summary_draft);
        setS106bDraft(portrait.referrals[0].s106b_draft);
      }
    } catch (err) {
      setError((err as Error).message);
    }
  };

  useEffect(() => {
    load();
  }, [caseId]);

  if (error && !data) {
    return (
      <div className="space-y-3">
        <button type="button" onClick={onBack} className="rounded border border-line bg-white px-3 py-1 text-xs">
          Back to Queue
        </button>
        <div className="rounded border border-red-700 bg-red-50 p-4 text-sm text-red-900">{error}</div>
      </div>
    );
  }

  if (!data) {
    return <p className="py-10 text-center text-sm text-muted">Loading Case Portrait...</p>;
  }

  const c = data.case;
  const evMap = new Map(data.evidence.map((e) => [e.id, e]));

  const openSource = (evidenceId: string | null, page: number, bbox: number[] | null, label: string) => {
    if (!evidenceId) return;
    const ev = evMap.get(evidenceId);
    if (!ev) return;
    setViewerTarget({
      evidenceId,
      filename: ev.filename,
      page: page || 1,
      pageCount: ev.page_count,
      bbox,
      label,
    });
  };

  const handleSaveAccountability = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/workbench/cases/${c.id}/accountability`, {
        method: "PATCH",
        body: JSON.stringify({ next_action: nextAction, blocker }),
      });
      setNotice("Accountability fields updated.");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleTransition = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!toStatus) return;
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/workbench/cases/${c.id}/transition`, {
        method: "POST",
        body: JSON.stringify({ to_status: toStatus, reason: transReason }),
      });
      setTransReason("");
      setNotice(`Transitioned case to ${toStatus}.`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleUploadEvidence = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setNotice(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("source", "officer_upload");
    try {
      const res = await apiFetch<{
        filename: string;
        quarantined: boolean;
        quarantine_reason?: string;
        facts_extracted: number;
      }>(`/api/workbench/cases/${c.id}/evidence`, { method: "POST", body: fd });
      if (res.quarantined) {
        setError(`QUARANTINED ${res.filename}: ${res.quarantine_reason}`);
      } else {
        setNotice(`Uploaded ${res.filename} (hashed & extracted ${res.facts_extracted} facts).`);
      }
      await load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      e.target.value = "";
    }
  };

  const handleReviewFact = async (factId: string, decision: "accepted" | "corrected" | "rejected") => {
    setError(null);
    let corrected_amount: string | undefined;
    let corrected_value: string | undefined;
    if (decision === "corrected") {
      const val = window.prompt("Enter corrected value (or decimal amount):");
      if (!val) return;
      corrected_value = val;
      if (/^\d+(\.\d+)?$/.test(val.replace(/,/g, ""))) {
        corrected_amount = val.replace(/,/g, "");
      }
    }
    try {
      await apiFetch(`/api/workbench/extracted-facts/${factId}/review`, {
        method: "POST",
        body: JSON.stringify({ decision, corrected_value, corrected_amount }),
      });
      setNotice(`Fact marked ${decision}.`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleAddManualEntry = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch(`/api/workbench/cases/${c.id}/financial-entries`, {
        method: "POST",
        body: JSON.stringify({
          entry_type: manualType,
          amount: manualAmount,
          reference_code: manualRef || null,
          description: manualDesc || "Manual officer entry",
        }),
      });
      setManualAmount("");
      setManualRef("");
      setManualDesc("");
      setNotice("Manual ledger entry recorded.");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleDecideSuggestion = async (sugId: string, status: "accepted" | "overridden" | "rejected") => {
    setError(null);
    const note = status === "overridden" ? window.prompt("Reason for override:") || "Officer override" : "";
    try {
      await apiFetch(`/api/workbench/suggestions/${sugId}/decide`, {
        method: "POST",
        body: JSON.stringify({ status, decision_note: note }),
      });
      setNotice(`Suggestion ${status}.`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleRunTriage = async () => {
    setError(null);
    try {
      await apiFetch(`/api/workbench/cases/${c.id}/triage/run`, { method: "POST" });
      setNotice("Triage suggestion generated.");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleRunSuperAgent = async () => {
    setError(null);
    try {
      const res = await apiFetch<{ provider_used: string; summary: string }>(
        `/api/workbench/cases/${c.id}/super-agent/run`,
        { method: "POST" }
      );
      setNotice(`Case Super Agent brief generated (${res.provider_used}).`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleVerifyPayment = async (obligationId: string, defaultAmount: string | null) => {
    const ref = window.prompt("M-Pesa / Bank Proof Reference:", "MPESA-SET-003");
    if (!ref) return;
    try {
      await apiFetch(`/api/workbench/obligations/${obligationId}/verify-payment`, {
        method: "POST",
        body: JSON.stringify({
          amount_verified: defaultAmount || "100000.00",
          reference_code: ref,
          notes: "Verified by officer",
        }),
      });
      setNotice("Instalment verified.");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleMarkMissed = async (obligationId: string) => {
    try {
      await apiFetch(`/api/workbench/obligations/${obligationId}/mark-missed`, { method: "POST" });
      setNotice("Default flag raised on missed instalment.");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleGenerateReferralDraft = async () => {
    setError(null);
    try {
      const res = await apiFetch<{ chronology_draft: string; summary_draft: string; s106b_draft: string }>(
        `/api/workbench/cases/${c.id}/referral/draft`,
        { method: "POST" }
      );
      setChronologyDraft(res.chronology_draft);
      setSummaryDraft(res.summary_draft);
      setS106bDraft(res.s106b_draft);
      setNotice("Referral drafts & DRAFT s106B certificate prepared.");
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleApproveReferral = async () => {
    setError(null);
    try {
      const res = await apiFetch<{ bundle_sha256: string; status: string }>(
        `/api/workbench/cases/${c.id}/referral/approve`,
        {
          method: "POST",
          body: JSON.stringify({
            target_body: "ADT",
            chronology_draft: chronologyDraft,
            summary_draft: summaryDraft,
            reason: "Officer approved referral to Advocates Disciplinary Tribunal",
          }),
        }
      );
      setNotice(`Referral approved (${res.status}). Bundle SHA-256: ${res.bundle_sha256.slice(0, 16)}...`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleDownloadBundle = async () => {
    try {
      const url = await fetchAuthorizedBlobUrl(`/api/workbench/cases/${c.id}/referral/bundle.zip`);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${c.reference_no}_referral_bundle.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleCorrectStatus = async () => {
    const target = window.prompt("Enter corrected status (e.g. UNDER_PRELIMINARY_INQUIRY):", c.status);
    if (!target) return;
    const reason = window.prompt("Mandatory reason for correcting status set in error:");
    if (!reason) return;
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/workbench/cases/${c.id}/correct-status`, {
        method: "POST",
        body: JSON.stringify({ to_status: target.trim(), reason }),
      });
      setNotice(`Status corrected to ${target.trim()} (logged & neutral notification sent).`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleDownloadEvidence = async (evidenceId: string, filename: string) => {
    try {
      const url = await fetchAuthorizedBlobUrl(`/api/workbench/evidence/${evidenceId}/download`);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleLoadAudio = async (evidenceId: string) => {
    try {
      const url = await fetchAuthorizedBlobUrl(`/api/workbench/evidence/${evidenceId}/download`);
      setAudioUrls((prev) => ({ ...prev, [evidenceId]: url }));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handlePublishQuestions = async () => {
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/api/workbench/cases/${c.id}/reconciliation/publish-questions`, { method: "POST" });
      setNotice("Suggested advocate questions saved as a proposal for the Letter Panel.");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleCreateSettlement = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    const n = Math.max(1, Number(settleCount) || 1);
    const totalNum = Number(settleTotal) || 0;
    const perInst = (totalNum / n).toFixed(2);
    const obligations = Array.from({ length: n }, (_, i) => {
      const due = new Date(Date.now() + (i + 1) * 30 * 86400 * 1000).toISOString();
      return {
        sequence_no: i + 1,
        amount_due: perInst,
        description: `Instalment ${i + 1} of ${n}`,
        due_at: due,
      };
    });
    try {
      await apiFetch(`/api/workbench/cases/${c.id}/settlement`, {
        method: "POST",
        body: JSON.stringify({
          total_agreed: totalNum.toFixed(2),
          terms_summary: settleTerms,
          non_financial_terms: settleNonFin || null,
          obligations,
        }),
      });
      setNotice("IHADR settlement terms and instalment schedule recorded.");
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const tabs: { key: TabKey; label: string }[] = [
    { key: "overview", label: "Case Portrait & Timeline" },
    { key: "evidence", label: "Evidence & Extraction" },
    { key: "reconciliation", label: "Funds Reconciliation (Hero)" },
    { key: "settlement", label: "Settlement & Referral" },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-line bg-white p-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={onBack} className="rounded border border-line px-2 py-0.5 text-xs hover:bg-gray-50">
              Back to Queue
            </button>
            <span className="font-mono text-base font-bold text-navy">{c.reference_no}</span>
            <StatusTag status={c.status} />
            <span className="text-xs text-muted">Public status: {c.public_status}</span>
          </div>
          <h1 className="mt-1 text-lg font-bold text-ink">{c.title}</h1>
          <p className="text-xs text-muted">{c.summary}</p>
        </div>

        <div className="flex flex-wrap gap-2">
          {c.clocks.map((clk) => (
            <CharterClockBadge key={clk.label} clock={clk} />
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded border border-red-700 bg-red-50 p-3 text-sm text-red-900" role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded border border-emerald-700 bg-emerald-50 p-3 text-sm text-emerald-900">
          {notice}
        </div>
      )}

      {/* Accountability & Manual Transition Bar */}
      <div className="grid gap-3 rounded border border-line bg-white p-3 md:grid-cols-2">
        <form onSubmit={handleSaveAccountability} className="flex flex-wrap items-end gap-2 text-xs">
          <div className="min-w-[160px] flex-1">
            <label className="block font-medium text-muted">Next Action (Required)</label>
            <input
              value={nextAction}
              onChange={(e) => setNextAction(e.target.value)}
              className="mt-0.5 w-full rounded border border-line px-2 py-1 text-ink"
              required
            />
          </div>
          <div className="min-w-[140px] flex-1">
            <label className="block font-medium text-muted">Blocker</label>
            <input
              value={blocker}
              onChange={(e) => setBlocker(e.target.value)}
              className="mt-0.5 w-full rounded border border-line px-2 py-1 text-ink"
            />
          </div>
          <button type="submit" className="rounded border border-navy bg-navy px-3 py-1 font-medium text-white">
            Save Owner/Blocker
          </button>
        </form>

        <form onSubmit={handleTransition} className="flex flex-wrap items-end gap-2 text-xs">
          <div className="min-w-[170px] flex-1">
            <label className="block font-medium text-muted">Transition Status (Human Decision)</label>
            <select
              value={toStatus}
              onChange={(e) => setToStatus(e.target.value)}
              className="mt-0.5 w-full rounded border border-line bg-white px-2 py-1 text-ink"
              disabled={data.allowed_next_statuses.length === 0}
            >
              {data.allowed_next_statuses.length === 0 ? (
                <option value="">No transitions for current role/status</option>
              ) : (
                data.allowed_next_statuses.map((st) => (
                  <option key={st.to_status} value={st.to_status}>
                    {st.to_status} ({st.public_status})
                  </option>
                ))
              )}
            </select>
          </div>
          <div className="min-w-[140px] flex-1">
            <label className="block font-medium text-muted">Decision Reason</label>
            <input
              value={transReason}
              onChange={(e) => setTransReason(e.target.value)}
              placeholder="Required on most edges"
              className="mt-0.5 w-full rounded border border-line px-2 py-1 text-ink"
            />
          </div>
          <button
            type="submit"
            disabled={data.allowed_next_statuses.length === 0}
            className="rounded border border-line bg-white px-3 py-1 font-medium text-ink hover:bg-gray-50 disabled:opacity-40"
          >
            Apply Transition
          </button>
          <button
            type="button"
            onClick={handleCorrectStatus}
            className="rounded border border-amber-700 bg-amber-50 px-2.5 py-1 font-medium text-amber-900 hover:bg-amber-100"
            title="Correct a status that was set in error (audited with mandatory reason)"
          >
            Correct Error
          </button>
        </form>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 border-b border-line">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`rounded-t border border-b-0 px-4 py-2 text-xs font-semibold ${
              tab === t.key ? "border-line bg-white text-navy" : "border-transparent bg-gray-100 text-muted"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: Overview & Timeline */}
      {tab === "overview" && (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <section className="rounded border border-line bg-white p-4">
              <h2 className="text-sm font-bold text-ink">Parties</h2>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                {c.parties.map((p) => (
                  <div key={p.id} className="rounded border border-line p-2.5 text-xs">
                    <div className="font-semibold uppercase text-muted">{p.role.replace(/_/g, " ")}</div>
                    <div className="mt-0.5 text-sm font-medium text-ink">{p.name}</div>
                    {p.admission_no && <div className="font-mono text-muted">LSK: {p.admission_no}</div>}
                    {p.firm_name && <div className="text-muted">Firm: {p.firm_name}</div>}
                  </div>
                ))}
              </div>
            </section>

            <section className="rounded border border-line bg-white p-4">
              <h2 className="text-sm font-bold text-ink">Evidence Matrix (Allegation vs Available vs Missing)</h2>
              <table className="mt-2 w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-line bg-gray-50 text-muted">
                    <th className="p-2">Allegation</th>
                    <th className="p-2">Evidence Available</th>
                    <th className="p-2">Missing Items</th>
                  </tr>
                </thead>
                <tbody>
                  {data.evidence_matrix.map((row, i) => (
                    <tr key={i} className="border-b border-line">
                      <td className="p-2">
                        <ClaimLabel type="allegation" />
                        <div className="mt-1 text-ink">{row.allegation}</div>
                      </td>
                      <td className="p-2 text-ink">
                        {row.evidence_available.length ? row.evidence_available.join(", ") : "None"}
                      </td>
                      <td className="p-2 text-amber-900">
                        {row.evidence_missing.length ? row.evidence_missing.join(", ") : "None flagged"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            <section className="rounded border border-line bg-white p-4">
              <h2 className="text-sm font-bold text-ink">Source-Linked Case Timeline</h2>
              <ul className="mt-2 divide-y divide-line text-xs">
                {data.events.map((ev) => (
                  <li key={ev.id} className="py-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <ClaimLabel type={ev.claim_label} />
                      <span className="font-mono text-muted">{ev.created_at.slice(0, 19).replace("T", " ")}</span>
                      <span className="text-muted">({ev.actor_role})</span>
                    </div>
                    <div className="mt-1 text-ink">{ev.summary}</div>
                  </li>
                ))}
              </ul>
            </section>

            <LegalAssistantPanel caseId={c.id} />
            <LetterPanel caseId={c.id} />
          </div>

          <div className="space-y-4">
            <section className="rounded border border-line bg-white p-4">
              <h2 className="text-sm font-bold text-ink">Related Matters (Officer Only)</h2>
              <p className="mt-1 text-[11px] text-muted">{related?.officer_only_notice}</p>

              <div className="mt-3 space-y-2 text-xs">
                <div className="font-semibold text-ink">Pending Allegations (Not Findings)</div>
                {related?.pending_matters.length ? (
                  related.pending_matters.map((m) => (
                    <div key={m.case_id} className="rounded border border-amber-400 bg-amber-50 p-2">
                      <div className="font-mono font-semibold">{m.reference_no}</div>
                      <div>{m.title}</div>
                      <div className="text-[11px] text-amber-900">{m.matter_label}</div>
                    </div>
                  ))
                ) : (
                  <p className="text-muted">None.</p>
                )}

                <div className="pt-2 font-semibold text-ink">Determined Matters</div>
                {related?.determined_matters.length ? (
                  related.determined_matters.map((m) => (
                    <div key={m.case_id} className="rounded border border-line bg-gray-50 p-2">
                      <div className="font-mono font-semibold">{m.reference_no}</div>
                      <div>{m.title}</div>
                      <div className="text-[11px] text-muted">{m.matter_label}</div>
                    </div>
                  ))
                ) : (
                  <p className="text-muted">None.</p>
                )}
              </div>
            </section>

            <section className="rounded border border-line bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-ink">Bounded Super Agent &amp; Proposals</h2>
                  <p className="text-[11px] text-muted">
                    Runs triage, evidence audit, deterministic reconciliation brief &amp; clock checks. Proposes only; never changes case status.
                  </p>
                </div>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    disabled={!aiEnabled}
                    onClick={handleRunSuperAgent}
                    className="rounded border border-navy bg-navy px-2.5 py-1 text-xs font-medium text-white disabled:opacity-40"
                  >
                    Run Super Agent
                  </button>
                  <button
                    type="button"
                    disabled={!aiEnabled}
                    onClick={handleRunTriage}
                    className="rounded border border-line bg-white px-2 py-1 text-xs text-ink disabled:opacity-40"
                  >
                    Run Triage
                  </button>
                </div>
              </div>
              <div className="mt-3 space-y-2 text-xs">
                {data.suggestions.map((s) => {
                  const p = s.payload as {
                    provider_used?: string;
                    summary?: string;
                    recommendations?: string[];
                    trace?: { step: string; provider: string; summary: string }[];
                  };
                  return (
                    <div key={s.id} className="rounded border border-line p-2.5">
                      <div className="flex justify-between font-semibold">
                        <span>{s.kind}</span>
                        <span className="uppercase text-muted">{s.status}</span>
                      </div>
                      {s.kind === "super_agent_brief" && p.summary ? (
                        <div className="mt-1.5 space-y-1.5">
                          <div className="text-[11px] text-muted">Provider: {p.provider_used || "stub"}</div>
                          <div className="text-ink">{p.summary}</div>
                          {p.recommendations && p.recommendations.length > 0 && (
                            <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-ink">
                              {p.recommendations.map((rec, i) => (
                                <li key={i}>{rec}</li>
                              ))}
                            </ul>
                          )}
                          {p.trace && p.trace.length > 0 && (
                            <div className="border-t border-line pt-1.5 text-[11px] text-muted">
                              {p.trace.map((st, i) => (
                                <div key={i}>
                                  <span className="font-mono text-ink">{st.step}</span> [{st.provider}]: {st.summary}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      ) : (
                        <pre className="mt-1 whitespace-pre-wrap break-words font-sans text-[11px] text-muted">
                          {JSON.stringify(s.payload, null, 2)}
                        </pre>
                      )}
                      {s.status === "pending" && (
                        <div className="mt-2 flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleDecideSuggestion(s.id, "accepted")}
                            className="rounded border border-emerald-700 bg-emerald-50 px-2 py-0.5 text-emerald-900"
                          >
                            Accept
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDecideSuggestion(s.id, "overridden")}
                            className="rounded border border-amber-700 bg-amber-50 px-2 py-0.5 text-amber-900"
                          >
                            Override
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDecideSuggestion(s.id, "rejected")}
                            className="rounded border border-red-700 bg-red-50 px-2 py-0.5 text-red-900"
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
                {data.suggestions.length === 0 && <p className="text-muted">No pending proposals.</p>}
              </div>
            </section>
          </div>
        </div>
      )}

      {/* TAB 2: Evidence & Extraction */}
      {tab === "evidence" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="space-y-4">
            <section className="rounded border border-line bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-ink">Immutable Evidence Vault</h2>
                <label className="cursor-pointer rounded border border-navy bg-navy px-3 py-1 text-xs font-medium text-white">
                  Upload PDF / Evidence
                  <input type="file" className="hidden" onChange={handleUploadEvidence} />
                </label>
              </div>
              <ul className="mt-3 divide-y divide-line text-xs">
                {data.evidence.map((ev) => (
                  <li key={ev.id} className="py-2">
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => openSource(ev.id, 1, null, "Evidence preview")}
                        className="font-semibold text-navy underline"
                      >
                        {ev.filename}
                      </button>
                      {ev.quarantined ? (
                        <span className="rounded border border-red-700 bg-red-50 px-1.5 py-0.5 font-semibold text-red-900">
                          QUARANTINED
                        </span>
                      ) : (
                        <span className="text-muted">{ev.page_count} page(s)</span>
                      )}
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] text-muted">
                      <span>SHA-256: {ev.sha256}</span>
                      <span className="space-x-2 font-sans">
                        <button
                          type="button"
                          onClick={() => handleDownloadEvidence(ev.id, ev.filename)}
                          className="text-navy underline"
                        >
                          Download Original
                        </button>
                        {ev.mime_type.startsWith("audio/") && !audioUrls[ev.id] && (
                          <button
                            type="button"
                            onClick={() => handleLoadAudio(ev.id)}
                            className="text-navy underline"
                          >
                            Play Audio
                          </button>
                        )}
                      </span>
                    </div>
                    {audioUrls[ev.id] && (
                      <audio controls src={audioUrls[ev.id]} className="mt-1.5 h-8 w-full" />
                    )}
                    {ev.quarantine_reason && (
                      <div className="mt-1 rounded border border-red-400 bg-red-50 p-1.5 text-red-900">
                        {ev.quarantine_reason}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </section>

            <section className="rounded border border-line bg-white p-4">
              <h2 className="text-sm font-bold text-ink">Extracted Facts (Officer Review)</h2>
              <table className="mt-2 w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-line bg-gray-50 text-muted">
                    <th className="p-2">Fact</th>
                    <th className="p-2">Source</th>
                    <th className="p-2">Status</th>
                    <th className="p-2">Review</th>
                  </tr>
                </thead>
                <tbody>
                  {data.extracted_facts.map((f) => (
                    <tr key={f.id} className="border-b border-line">
                      <td className="p-2">
                        <div className="font-medium text-ink">{f.label}</div>
                        <div className="font-mono text-ink">{f.value}</div>
                      </td>
                      <td className="p-2">
                        <button
                          type="button"
                          onClick={() => openSource(f.evidence_id, f.page, f.bbox, `${f.label}: ${f.value}`)}
                          className="text-navy underline"
                        >
                          Page {f.page}
                        </button>
                      </td>
                      <td className="p-2 uppercase text-muted">{f.review_status}</td>
                      <td className="p-2 space-x-1">
                        <button
                          type="button"
                          onClick={() => handleReviewFact(f.id, "accepted")}
                          className="rounded border border-emerald-700 px-1.5 py-0.5 text-emerald-900"
                        >
                          Accept
                        </button>
                        <button
                          type="button"
                          onClick={() => handleReviewFact(f.id, "corrected")}
                          className="rounded border border-amber-700 px-1.5 py-0.5 text-amber-900"
                        >
                          Correct
                        </button>
                        <button
                          type="button"
                          onClick={() => handleReviewFact(f.id, "rejected")}
                          className="rounded border border-red-700 px-1.5 py-0.5 text-red-900"
                        >
                          Reject
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>

          <div>
            {viewerTarget ? (
              <DocumentViewer
                evidenceId={viewerTarget.evidenceId}
                filename={viewerTarget.filename}
                page={viewerTarget.page}
                pageCount={viewerTarget.pageCount}
                bbox={viewerTarget.bbox}
                highlightLabel={viewerTarget.label}
              />
            ) : (
              <div className="rounded border border-line bg-white p-8 text-center text-xs text-muted">
                Select any evidence document or fact to inspect its source page.
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: Funds Reconciliation (Hero Feature) */}
      {tab === "reconciliation" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="space-y-4">
            <div className="rounded border border-amber-700 bg-amber-50 p-3 text-xs font-medium text-amber-950">
              Caveat: {data.reconciliation.caveat}
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded border border-line bg-white p-3">
                <div className="text-[11px] uppercase text-muted">Received</div>
                <div className="mt-1 font-mono text-base font-bold tabular-nums text-ink">
                  KES {Number(data.reconciliation.received).toLocaleString("en-KE", { minimumFractionDigits: 2 })}
                </div>
              </div>
              <div className="rounded border border-line bg-white p-3">
                <div className="text-[11px] uppercase text-muted">Paid to Client</div>
                <div className="mt-1 font-mono text-base font-bold tabular-nums text-ink">
                  KES {Number(data.reconciliation.paid_to_client).toLocaleString("en-KE", { minimumFractionDigits: 2 })}
                </div>
              </div>
              <div className="rounded border border-line bg-white p-3">
                <div className="text-[11px] uppercase text-muted">Documented Fees</div>
                <div className="mt-1 font-mono text-base font-bold tabular-nums text-ink">
                  KES {Number(data.reconciliation.documented_fees).toLocaleString("en-KE", { minimumFractionDigits: 2 })}
                </div>
              </div>
              <div className="rounded border border-red-700 bg-red-50 p-3">
                <div className="text-[11px] uppercase text-red-900">Unexplained</div>
                <div className="mt-1 font-mono text-base font-bold tabular-nums text-red-900">
                  KES{" "}
                  {Number(data.reconciliation.unexplained_difference).toLocaleString("en-KE", {
                    minimumFractionDigits: 2,
                  })}
                </div>
              </div>
            </div>

            {data.reconciliation.deduplicated_references.length > 0 && (
              <div className="rounded border border-line bg-white p-3 text-xs text-muted">
                Deduplicated receipt references excluded from double-counting:{" "}
                <span className="font-mono font-semibold text-ink">
                  {data.reconciliation.deduplicated_references.join(", ")}
                </span>
              </div>
            )}

            <section className="rounded border border-line bg-white p-4">
              <h2 className="text-sm font-bold text-ink">Approved Ledger Entries (Click Figure to Open Source)</h2>
              <table className="mt-2 w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-line bg-gray-50 text-muted">
                    <th className="p-2">Type</th>
                    <th className="p-2">Description / Ref</th>
                    <th className="p-2">Amount (KES)</th>
                    <th className="p-2">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {data.reconciliation.entries.map((row) => (
                    <tr key={row.id} className="border-b border-line">
                      <td className="p-2 font-mono">{row.entry_type}</td>
                      <td className="p-2">
                        <div>{row.description}</div>
                        {row.reference_code && <div className="font-mono text-muted">{row.reference_code}</div>}
                      </td>
                      <td className="p-2 font-mono font-semibold tabular-nums">
                        <button
                          type="button"
                          onClick={() =>
                            openSource(row.evidence_id, row.page, row.bbox, `${row.description}: KES ${row.amount}`)
                          }
                          className="text-navy underline"
                        >
                          {Number(row.amount).toLocaleString("en-KE", { minimumFractionDigits: 2 })}
                        </button>
                      </td>
                      <td className="p-2 text-muted">{row.evidence_id ? `Page ${row.page}` : "Manual"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            <form onSubmit={handleAddManualEntry} className="rounded border border-line bg-white p-4 text-xs">
              <h3 className="font-bold text-ink">Add Approved Financial Entry Manually (AI-Off Fallback)</h3>
              <div className="mt-2 grid gap-2 sm:grid-cols-4">
                <select
                  value={manualType}
                  onChange={(e) => setManualType(e.target.value)}
                  className="rounded border border-line bg-white px-2 py-1"
                >
                  <option value="received">received</option>
                  <option value="paid_to_client">paid_to_client</option>
                  <option value="documented_fee">documented_fee</option>
                </select>
                <input
                  value={manualAmount}
                  onChange={(e) => setManualAmount(e.target.value)}
                  placeholder="Amount (e.g. 50000.00)"
                  className="rounded border border-line px-2 py-1"
                  required
                />
                <input
                  value={manualRef}
                  onChange={(e) => setManualRef(e.target.value)}
                  placeholder="Ref (optional)"
                  className="rounded border border-line px-2 py-1"
                />
                <input
                  value={manualDesc}
                  onChange={(e) => setManualDesc(e.target.value)}
                  placeholder="Description"
                  className="rounded border border-line px-2 py-1"
                  required
                />
              </div>
              <button type="submit" className="mt-2 rounded border border-navy bg-navy px-3 py-1 font-medium text-white">
                Add to Deterministic Ledger
              </button>
            </form>

            {data.reconciliation.suggested_questions.length > 0 && (
              <section className="rounded border border-line bg-white p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-bold text-ink">Suggested Questions for Advocate</h3>
                  <button
                    type="button"
                    onClick={handlePublishQuestions}
                    className="rounded border border-line bg-white px-2.5 py-1 font-medium text-navy hover:bg-gray-50"
                  >
                    Send Questions to Letter Panel
                  </button>
                </div>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-ink">
                  {data.reconciliation.suggested_questions.map((q, i) => (
                    <li key={i}>{q}</li>
                  ))}
                </ul>
              </section>
            )}
          </div>

          <div>
            {viewerTarget ? (
              <DocumentViewer
                evidenceId={viewerTarget.evidenceId}
                filename={viewerTarget.filename}
                page={viewerTarget.page}
                pageCount={viewerTarget.pageCount}
                bbox={viewerTarget.bbox}
                highlightLabel={viewerTarget.label}
              />
            ) : (
              <div className="rounded border border-line bg-white p-8 text-center text-xs text-muted">
                Click any monetary figure in the ledger to open its source page.
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: Settlement & Referral */}
      {tab === "settlement" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="rounded border border-line bg-white p-4 text-xs">
            <h2 className="text-sm font-bold text-ink">IHADR Settlement Compliance Tracker</h2>
            {data.settlement ? (
              <div className="mt-2 space-y-3">
                <div>
                  <strong>Agreed Total:</strong> KES{" "}
                  {Number(data.settlement.total_agreed).toLocaleString("en-KE", { minimumFractionDigits: 2 })} ·{" "}
                  <strong>Status:</strong> <span className="uppercase">{data.settlement.status}</span>
                </div>
                <p className="text-muted">{data.settlement.terms_summary}</p>
                {data.settlement.non_financial_terms && (
                  <p className="text-muted">
                    <strong>Non-financial:</strong> {data.settlement.non_financial_terms}
                  </p>
                )}

                <table className="w-full border-collapse text-left">
                  <thead>
                    <tr className="border-b border-line bg-gray-50 text-muted">
                      <th className="p-2">#</th>
                      <th className="p-2">Description</th>
                      <th className="p-2">Due (KES)</th>
                      <th className="p-2">Status</th>
                      <th className="p-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.settlement.obligations.map((ob) => (
                      <tr key={ob.id} className="border-b border-line">
                        <td className="p-2 font-mono">{ob.sequence_no}</td>
                        <td className="p-2">{ob.description}</td>
                        <td className="p-2 font-mono tabular-nums">{ob.amount_due}</td>
                        <td className="p-2 font-mono">
                          <span
                            className={
                              ob.status === "missed_default"
                                ? "font-semibold text-red-800"
                                : ob.status === "paid_verified"
                                  ? "font-semibold text-emerald-800"
                                  : ""
                            }
                          >
                            {ob.status}
                          </span>
                        </td>
                        <td className="p-2 space-x-1">
                          {ob.status !== "paid_verified" && (
                            <button
                              type="button"
                              onClick={() => handleVerifyPayment(ob.id, ob.amount_due)}
                              className="rounded border border-emerald-700 px-2 py-0.5 text-emerald-900"
                            >
                              Verify Payment
                            </button>
                          )}
                          {ob.status === "pending" && (
                            <button
                              type="button"
                              onClick={() => handleMarkMissed(ob.id)}
                              className="rounded border border-red-700 px-2 py-0.5 text-red-900"
                            >
                              Flag Missed
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <form onSubmit={handleCreateSettlement} className="mt-3 space-y-2.5">
                <p className="text-muted">No IHADR settlement recorded yet. Record agreed settlement terms:</p>
                <div className="grid gap-2 sm:grid-cols-2">
                  <div>
                    <label className="block font-medium text-muted">Total Agreed (KES)</label>
                    <input
                      value={settleTotal}
                      onChange={(e) => setSettleTotal(e.target.value)}
                      className="mt-0.5 w-full rounded border border-line px-2 py-1"
                      required
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-muted">Instalments</label>
                    <input
                      type="number"
                      min={1}
                      max={24}
                      value={settleCount}
                      onChange={(e) => setSettleCount(Number(e.target.value))}
                      className="mt-0.5 w-full rounded border border-line px-2 py-1"
                      required
                    />
                  </div>
                </div>
                <div>
                  <label className="block font-medium text-muted">Financial Terms Summary</label>
                  <input
                    value={settleTerms}
                    onChange={(e) => setSettleTerms(e.target.value)}
                    className="mt-0.5 w-full rounded border border-line px-2 py-1"
                    required
                  />
                </div>
                <div>
                  <label className="block font-medium text-muted">Non-Financial Obligations</label>
                  <input
                    value={settleNonFin}
                    onChange={(e) => setSettleNonFin(e.target.value)}
                    className="mt-0.5 w-full rounded border border-line px-2 py-1"
                  />
                </div>
                <button type="submit" className="rounded border border-navy bg-navy px-3 py-1.5 font-medium text-white">
                  Record IHADR Settlement
                </button>
              </form>
            )}
          </section>

          <section className="space-y-3 rounded border border-line bg-white p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h2 className="text-sm font-bold text-ink">Tribunal Referral &amp; Bundle Export</h2>
                <SimulatedBadge label="ADT Simulated" />
              </div>
              <button
                type="button"
                onClick={handleGenerateReferralDraft}
                className="rounded border border-line bg-white px-3 py-1 font-medium text-ink hover:bg-gray-50"
              >
                Generate Drafts &amp; s106B
              </button>
            </div>

            <div>
              <label className="block font-medium text-muted">Chronology Draft</label>
              <textarea
                rows={4}
                value={chronologyDraft}
                onChange={(e) => setChronologyDraft(e.target.value)}
                className="mt-1 w-full rounded border border-line p-2 font-mono text-[11px]"
              />
            </div>

            <div>
              <label className="block font-medium text-muted">Referral Summary Draft</label>
              <textarea
                rows={5}
                value={summaryDraft}
                onChange={(e) => setSummaryDraft(e.target.value)}
                className="mt-1 w-full rounded border border-line p-2 font-mono text-[11px]"
              />
            </div>

            {s106bDraft && (
              <div>
                <label className="block font-medium text-muted">Draft Evidence Act s.106B Certificate</label>
                <pre className="mt-1 max-h-40 overflow-auto rounded border border-line bg-gray-50 p-2 text-[11px]">
                  {s106bDraft}
                </pre>
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleApproveReferral}
                className="rounded border border-navy bg-navy px-3 py-1.5 font-medium text-white"
              >
                Approve Referral &amp; Build Bundle
              </button>
              {data.referrals.some((r) => r.has_bundle) && (
                <button
                  type="button"
                  onClick={handleDownloadBundle}
                  className="rounded border border-emerald-700 bg-emerald-50 px-3 py-1.5 font-medium text-emerald-900"
                >
                  Download Referral Bundle (.zip)
                </button>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
