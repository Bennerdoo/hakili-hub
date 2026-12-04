import React from "react";
import { SimulatedBadge } from "../../ui/SimulatedBadge";

export function MwananchiPortal() {
  return (
    <section className="space-y-3 border border-line bg-white p-6">
      <div className="flex items-center gap-2">
        <h1 className="text-lg font-bold text-ink">Mwananchi Portal (Citizen Intake &amp; Status)</h1>
        <SimulatedBadge label="Owner: Moses" />
      </div>
      <p className="text-sm text-muted">
        This portal is owned end to end by <strong>Moses</strong> in{" "}
        <code className="font-mono">frontend/src/portals/mwananchi/</code> and{" "}
        <code className="font-mono">backend/app/portals/mwananchi/</code>.
      </p>
      <ul className="list-disc space-y-1 pl-5 text-xs text-ink">
        <li>Bilingual EN/SW intake PWA with Kiswahili voice note &amp; uncertain-span review</li>
        <li>Non-blocking completeness checklist, mandate explainer &amp; simulated LSK/SMS screens</li>
        <li>Core intake APIs ready: <code className="font-mono">create_case()</code>, <code className="font-mono">add_evidence()</code>, <code className="font-mono">LSKAdapter</code></li>
      </ul>
    </section>
  );
}
