import React from "react";

type ClaimType = "allegation" | "advocate_claim" | "finding" | "system";

const STYLES: Record<ClaimType, { text: string; cls: string }> = {
  allegation: {
    text: "Complainant Allegation",
    cls: "border-slate-400 bg-slate-100 text-slate-900",
  },
  advocate_claim: {
    text: "Advocate's Claim",
    cls: "border-amber-700 bg-amber-50 text-amber-900",
  },
  finding: {
    text: "Officer Finding",
    cls: "border-emerald-700 bg-emerald-50 text-emerald-900",
  },
  system: {
    text: "System Record",
    cls: "border-gray-300 bg-gray-100 text-gray-800",
  },
};

export function ClaimLabel({ type }: { type: string }) {
  const key = (type in STYLES ? type : "system") as ClaimType;
  const spec = STYLES[key];
  return (
    <span className={`inline-block rounded border px-1.5 py-0.5 text-[11px] font-medium ${spec.cls}`}>
      {spec.text}
    </span>
  );
}
