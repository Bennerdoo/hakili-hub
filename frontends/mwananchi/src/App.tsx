import React from "react";
import { AppShell, AuthProvider, I18nProvider, SimulatedBadge, useAuth } from "@hakili/shared";

function MwananchiRoot() {
  const { loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper text-sm text-muted">
        Connecting to Hakili-hub API...
      </div>
    );
  }
  return (
    <AppShell activePortal="mwananchi">
      <section className="space-y-3 rounded border border-line bg-white p-6">
        <div className="flex items-center gap-2">
          <h1 className="text-lg font-bold text-ink">Mwananchi Portal (Citizen Intake &amp; Status)</h1>
          <SimulatedBadge label="Owner: Moses" />
        </div>
        <p className="text-sm text-muted">
          Independent Vite app owned end to end by <strong>Moses</strong> in{" "}
          <code className="font-mono">frontends/mwananchi/</code>,{" "}
          <code className="font-mono">backend/app/portals/mwananchi/</code>, and{" "}
          <code className="font-mono">ai/asr/</code> + <code className="font-mono">ai/intake/</code>.
        </p>
        <ul className="list-disc space-y-1 pl-5 text-xs text-ink">
          <li>Bilingual EN/SW intake PWA with MsingiAI Sauti voice note &amp; uncertain-span review</li>
          <li>Non-blocking completeness checklist, mandate explainer &amp; simulated LSK/SMS screens</li>
          <li>Core APIs ready: <code className="font-mono">create_case()</code>, <code className="font-mono">add_evidence()</code>, <code className="font-mono">msingi_voice</code></li>
        </ul>
      </section>
    </AppShell>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <AuthProvider defaultUsername="amina">
        <MwananchiRoot />
      </AuthProvider>
    </I18nProvider>
  );
}
