import React from "react";

export function LetterPanel({ caseId }: { caseId: string }) {
  return (
    <section className="rounded border border-line bg-white p-4">
      <h3 className="text-sm font-semibold text-ink">Advocate Notice &amp; Letter Panel (Widget Slot)</h3>
      <p className="mt-1 text-xs text-muted">
        Owned by Cyprian (<code className="font-mono">frontends/legal-widgets/src/LetterPanel.tsx</code>).
        Mounted inside Officer Workbench for case <code className="font-mono">{caseId}</code>.
      </p>
    </section>
  );
}
