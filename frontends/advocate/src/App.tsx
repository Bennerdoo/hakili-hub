import React from "react";
import { AppShell, AuthProvider, I18nProvider, SimulatedBadge, useAuth } from "@hakili/shared";

function AdvocateRoot() {
  const { loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper text-sm text-muted">
        Connecting to Hakili-hub API...
      </div>
    );
  }
  return (
    <AppShell activePortal="advocate">
      <section className="space-y-3 rounded border border-line bg-white p-6">
        <div className="flex items-center gap-2">
          <h1 className="text-lg font-bold text-ink">Advocate Portal (Scoped Respondent Channel)</h1>
          <SimulatedBadge label="Owner: Cyprian" />
        </div>
        <p className="text-sm text-muted">
          Independent Vite app owned end to end by <strong>Cyprian</strong> in{" "}
          <code className="font-mono">frontends/advocate/</code>,{" "}
          <code className="font-mono">frontends/legal-widgets/</code>, and{" "}
          <code className="font-mono">backend/app/portals/advocate/</code> +{" "}
          <code className="font-mono">backend/app/portals/legal/</code>.
        </p>
        <ul className="list-disc space-y-1 pl-5 text-xs text-ink">
          <li>Scoped access: advocates see only officer-approved notices addressed to them</li>
          <li>Response submission, document upload (<code className="font-mono">add_evidence()</code>), and submission receipt</li>
          <li>Seeded demo stage ready at <code className="font-mono">HKH-2026-0003</code> (Awaiting Advocate Response)</li>
        </ul>
      </section>
    </AppShell>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <AuthProvider defaultUsername="advocate_kamau">
        <AdvocateRoot />
      </AuthProvider>
    </I18nProvider>
  );
}
