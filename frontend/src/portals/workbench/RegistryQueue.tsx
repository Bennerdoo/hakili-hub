import React, { useEffect, useState } from "react";
import { apiFetch } from "../../shell/api";
import { useAuth } from "../../shell/auth";
import { CharterClock, CharterClockBadge } from "../../ui/CharterClockBadge";
import { SimulatedBadge } from "../../ui/SimulatedBadge";
import { StatusTag } from "../../ui/StatusTag";

export interface QueueCase {
  id: string;
  reference_no: string;
  title: string;
  summary: string;
  status: string;
  public_status: string;
  category: string;
  is_unlicensed_track: boolean;
  claimed_amount: string;
  currency: string;
  duplicate_of_id: string | null;
  owner_id: string | null;
  owner_name: string | null;
  next_action: string;
  blocker: string;
  age_days: number;
  clocks: CharterClock[];
  parties: {
    id: string;
    role: string;
    name: string;
    admission_no: string | null;
    firm_name: string | null;
    is_lsk_verified: boolean | null;
  }[];
}

interface Officer {
  id: string;
  username: string;
  full_name: string;
  role: string;
  firm_affiliation: string | null;
}

interface Props {
  onOpenCase: (caseId: string) => void;
}

export function RegistryQueue({ onOpenCase }: Props) {
  const { user } = useAuth();
  const [cases, setCases] = useState<QueueCase[]>([]);
  const [officers, setOfficers] = useState<Officer[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [assignCaseId, setAssignCaseId] = useState<string | null>(null);
  const [selectedOfficerId, setSelectedOfficerId] = useState("");
  const [dupTargetByCase, setDupTargetByCase] = useState<Record<string, string>>({});

  const load = async () => {
    setError(null);
    try {
      const qs = statusFilter ? `?status_filter=${encodeURIComponent(statusFilter)}` : "";
      const [qData, oData] = await Promise.all([
        apiFetch<QueueCase[]>(`/api/workbench/queue${qs}`),
        apiFetch<Officer[]>("/api/workbench/officers"),
      ]);
      setCases(qData);
      setOfficers(oData);
      if (oData.length > 0 && !selectedOfficerId) {
        setSelectedOfficerId(oData[0].id);
      }
    } catch (err) {
      setError((err as Error).message);
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter, user?.username]);

  const handleLskLookup = async (c: QueueCase) => {
    setError(null);
    setNotice(null);
    const adv = c.parties.find((p) => p.role === "respondent_advocate" || p.role === "unlicensed_practitioner");
    try {
      const res = await apiFetch<{ found: boolean; name: string | null; firm_name: string | null; recommended_track: string }>(
        `/api/workbench/cases/${c.id}/lsk-lookup`,
        {
          method: "POST",
          body: JSON.stringify({ admission_no: adv?.admission_no || "", name: adv?.name || "" }),
        }
      );
      setNotice(
        `LSK Lookup (Simulated): ${res.found ? `Matched ${res.name} (${res.firm_name})` : "Not found on roll -> Unlicensed-practice track"}`
      );
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleAssign = async (caseId: string) => {
    if (!selectedOfficerId) return;
    setError(null);
    setNotice(null);
    try {
      const res = await apiFetch<{ owner_name: string; status: string }>(`/api/workbench/cases/${caseId}/assign`, {
        method: "POST",
        body: JSON.stringify({ officer_id: selectedOfficerId }),
      });
      setNotice(`Assigned to ${res.owner_name}. Status is now ${res.status}.`);
      setAssignCaseId(null);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleLinkDuplicate = async (caseId: string) => {
    const targetId = dupTargetByCase[caseId];
    if (!targetId) return;
    setError(null);
    try {
      const res = await apiFetch<{ duplicate_of_ref: string }>(`/api/workbench/cases/${caseId}/link-duplicate`, {
        method: "POST",
        body: JSON.stringify({ duplicate_of_id: targetId }),
      });
      setNotice(`Non-destructive duplicate link saved -> ${res.duplicate_of_ref}`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const canAssign = user && ["registry", "admin"].includes(user.role);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border border-line bg-white p-4">
        <div>
          <h1 className="text-lg font-bold text-ink">Officer Workbench — Case Queue</h1>
          <p className="text-xs text-muted">
            {user?.role === "registry" || user?.role === "admin"
              ? "Registry view: all intake and active files."
              : "Assigned officer view: showing only files assigned to you (cross-case isolation enforced)."}
          </p>
        </div>

        <label className="flex items-center gap-2 text-xs text-muted">
          <span>Filter status:</span>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="border border-line bg-white px-2 py-1 text-xs text-ink"
          >
            <option value="">All accessible statuses</option>
            <option value="RECEIVED">RECEIVED</option>
            <option value="UNDER_PRELIMINARY_INQUIRY">UNDER_PRELIMINARY_INQUIRY</option>
            <option value="AWAITING_ADVOCATE_RESPONSE">AWAITING_ADVOCATE_RESPONSE</option>
            <option value="ADVOCATE_RESPONSE_RECEIVED">ADVOCATE_RESPONSE_RECEIVED</option>
            <option value="SETTLEMENT_MONITORING">SETTLEMENT_MONITORING</option>
            <option value="SETTLEMENT_DEFAULTED">SETTLEMENT_DEFAULTED</option>
            <option value="REFERRED_TO_ADT">REFERRED_TO_ADT</option>
            <option value="UNLICENSED_PRACTICE_TRACK">UNLICENSED_PRACTICE_TRACK</option>
            <option value="OUT_OF_MANDATE_PROPOSED">OUT_OF_MANDATE_PROPOSED</option>
          </select>
        </label>
      </div>

      {error && (
        <div className="border border-red-700 bg-red-50 p-3 text-sm text-red-900" role="alert">
          <strong>Blocked / Error:</strong> {error}
        </div>
      )}

      {notice && (
        <div className="border border-emerald-700 bg-emerald-50 p-3 text-sm text-emerald-900">
          {notice}
        </div>
      )}

      <div className="overflow-x-auto border border-line bg-white">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-line bg-gray-50 text-muted">
              <th className="p-3 font-semibold">Reference / Title</th>
              <th className="p-3 font-semibold">Status &amp; Track</th>
              <th className="p-3 font-semibold">Claimed (KES)</th>
              <th className="p-3 font-semibold">Owner / Next Action / Blocker</th>
              <th className="p-3 font-semibold">Charter Clocks</th>
              <th className="p-3 font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody>
            {cases.map((c) => (
              <tr key={c.id} className="border-b border-line align-top hover:bg-gray-50">
                <td className="p-3">
                  <button
                    type="button"
                    onClick={() => onOpenCase(c.id)}
                    className="font-mono text-sm font-semibold text-navy underline"
                  >
                    {c.reference_no}
                  </button>
                  <div className="mt-1 font-medium text-ink">{c.title}</div>
                  <div className="mt-1 text-muted">
                    Age: {c.age_days}d · Category: {c.category}
                  </div>
                  {c.duplicate_of_id && (
                    <div className="mt-1 text-amber-900">Linked as potential duplicate (non-destructive)</div>
                  )}
                </td>

                <td className="p-3 space-y-1">
                  <div>
                    <StatusTag status={c.status} />
                  </div>
                  <div className="text-muted">Public: {c.public_status}</div>
                  {c.is_unlicensed_track && (
                    <div className="border border-amber-700 bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-900">
                      Unlicensed-Practice Track
                    </div>
                  )}
                </td>

                <td className="p-3 font-mono tabular-nums text-ink">
                  {Number(c.claimed_amount).toLocaleString("en-KE", { minimumFractionDigits: 2 })}
                </td>

                <td className="p-3 space-y-1">
                  <div>
                    <span className="text-muted">Owner:</span>{" "}
                    <span className="font-medium text-ink">{c.owner_name || "Unassigned"}</span>
                  </div>
                  <div>
                    <span className="text-muted">Next:</span> {c.next_action}
                  </div>
                  <div>
                    <span className="text-muted">Blocker:</span>{" "}
                    <span className={c.blocker !== "None" ? "font-medium text-red-800" : ""}>{c.blocker}</span>
                  </div>
                </td>

                <td className="p-3 space-y-1">
                  {c.clocks.slice(0, 2).map((clk) => (
                    <CharterClockBadge key={clk.label} clock={clk} />
                  ))}
                </td>

                <td className="p-3 space-y-2">
                  <button
                    type="button"
                    onClick={() => onOpenCase(c.id)}
                    className="block w-full border border-navy bg-navy px-2.5 py-1 text-center font-medium text-white hover:opacity-90"
                  >
                    Open Case Portrait
                  </button>

                  {canAssign && (
                    <>
                      <button
                        type="button"
                        onClick={() => handleLskLookup(c)}
                        className="flex w-full items-center justify-center gap-1 border border-line bg-white px-2 py-1 text-ink hover:bg-gray-50"
                      >
                        <span>LSK Lookup</span>
                        <SimulatedBadge />
                      </button>

                      <button
                        type="button"
                        onClick={() => setAssignCaseId(assignCaseId === c.id ? null : c.id)}
                        className="block w-full border border-line bg-white px-2 py-1 text-ink hover:bg-gray-50"
                      >
                        Assign (Conflict Check)
                      </button>

                      {assignCaseId === c.id && (
                        <div className="space-y-1.5 border border-line bg-gray-50 p-2">
                          <select
                            value={selectedOfficerId}
                            onChange={(e) => setSelectedOfficerId(e.target.value)}
                            className="w-full border border-line bg-white px-1.5 py-1 text-xs"
                          >
                            {officers.map((o) => (
                              <option key={o.id} value={o.id}>
                                {o.full_name} ({o.firm_affiliation || "Independent"})
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            onClick={() => handleAssign(c.id)}
                            className="w-full border border-navy bg-navy px-2 py-1 text-white"
                          >
                            Confirm Assignment
                          </button>
                        </div>
                      )}

                      <div className="flex gap-1">
                        <select
                          value={dupTargetByCase[c.id] || ""}
                          onChange={(e) =>
                            setDupTargetByCase((prev) => ({ ...prev, [c.id]: e.target.value }))
                          }
                          className="w-28 border border-line bg-white px-1 py-0.5 text-[11px]"
                        >
                          <option value="">Link dup...</option>
                          {cases
                            .filter((other) => other.id !== c.id)
                            .map((other) => (
                              <option key={other.id} value={other.id}>
                                {other.reference_no}
                              </option>
                            ))}
                        </select>
                        <button
                          type="button"
                          onClick={() => handleLinkDuplicate(c.id)}
                          className="border border-line bg-white px-1.5 py-0.5 text-[11px]"
                        >
                          Link
                        </button>
                      </div>
                    </>
                  )}
                </td>
              </tr>
            ))}

            {cases.length === 0 && (
              <tr>
                <td colSpan={6} className="p-6 text-center text-muted">
                  No accessible cases in this queue for role <strong>{user?.role}</strong>.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
