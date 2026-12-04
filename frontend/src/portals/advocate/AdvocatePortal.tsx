import React from "react";
import { SimulatedBadge } from "../../ui/SimulatedBadge";

export function AdvocatePortal() {
  return (
    <section className="space-y-3 border border-line bg-white p-6">
      <div className="flex items-center gap-2">
        <h1 className="text-lg font-bold text-ink">Advocate Portal (Scoped Respondent Channel)</h1>
        <SimulatedBadge label="Owner: Cyprian" />
      </div>
      <p className="text-sm text-muted">
        This portal is owned end to end by <strong>Cyprian</strong> in{" "}
        <code className="font-mono">frontend/src/portals/advocate/</code> and{" "}
        <code className="font-mono">backend/app/portals/advocate/</code>.
      </p>
      <ul className="list-disc space-y-1 pl-5 text-xs text-ink">
        <li>Scoped access: advocates see only officer-approved notices addressed to them</li>
        <li>Response submission, document upload (<code className="font-mono">add_evidence()</code>), and submission receipt</li>
        <li>Seeded demo stage ready at <code className="font-mono">HKH-2026-0003</code> (Awaiting Advocate Response)</li>
      </ul>
    </section>
  );
}
