import React from "react";

export function SimulatedBadge({ label = "Simulated" }: { label?: string }) {
  return (
    <span className="inline-block rounded border border-amber-700 bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium uppercase tracking-wide text-amber-900">
      {label}
    </span>
  );
}
