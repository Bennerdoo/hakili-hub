import React from "react";

export function LegalAssistantPanel({ caseId }: { caseId: string }) {
  return (
    <section className="rounded border border-line bg-white p-4">
      <h3 className="text-sm font-semibold text-ink">Legal Assistant (Widget Slot)</h3>
      <p className="mt-1 text-xs text-muted">
        Owned by Cyprian (<code className="font-mono">frontends/legal-widgets/src/LegalAssistantPanel.tsx</code>).
        Mounted inside Officer Workbench for case <code className="font-mono">{caseId}</code>.
      </p>
    </section>
  );
}
