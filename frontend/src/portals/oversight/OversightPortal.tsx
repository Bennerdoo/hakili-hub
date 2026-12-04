import React from "react";
import { SimulatedBadge } from "../../ui/SimulatedBadge";

export function OversightPortal() {
  return (
    <section className="space-y-3 border border-line bg-white p-6">
      <div className="flex items-center gap-2">
        <h1 className="text-lg font-bold text-ink">Oversight View (Leadership &amp; Audit)</h1>
        <SimulatedBadge label="Owner: Moses" />
      </div>
      <p className="text-sm text-muted">
        This portal is owned end to end by <strong>Moses</strong> in{" "}
        <code className="font-mono">frontend/src/portals/oversight/</code> and{" "}
        <code className="font-mono">backend/app/portals/oversight/</code>.
      </p>
      <ul className="list-disc space-y-1 pl-5 text-xs text-ink">
        <li>Blockers board, 7/30/90-day charter clocks &amp; one-click Gazette quarterly statistics</li>
        <li>Audit chain verification screen calling <code className="font-mono">GET /api/audit/verify</code></li>
        <li>Five-division architecture &amp; roadmap summary</li>
      </ul>
    </section>
  );
}
