import React from "react";
import { AppShell, AuthProvider, I18nProvider, SimulatedBadge, useAuth } from "@hakili/shared";

function OversightRoot() {
  const { loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper text-sm text-muted">
        Connecting to Hakili-hub API...
      </div>
    );
  }
  return (
    <AppShell activePortal="oversight">
      <section className="space-y-3 rounded border border-line bg-white p-6">
        <div className="flex items-center gap-2">
          <h1 className="text-lg font-bold text-ink">Oversight View (Leadership &amp; Audit)</h1>
          <SimulatedBadge label="Owner: Moses" />
        </div>
        <p className="text-sm text-muted">
          Independent Vite app owned end to end by <strong>Moses</strong> in{" "}
          <code className="font-mono">frontends/oversight/</code> and{" "}
          <code className="font-mono">backend/app/portals/oversight/</code>.
        </p>
        <ul className="list-disc space-y-1 pl-5 text-xs text-ink">
          <li>Blockers board, 7/30/90-day charter clocks &amp; one-click Gazette quarterly statistics</li>
          <li>Audit chain verification screen calling <code className="font-mono">GET /api/audit/verify</code></li>
          <li>Five-division architecture &amp; roadmap summary</li>
        </ul>
      </section>
    </AppShell>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <AuthProvider defaultUsername="leadership1">
        <OversightRoot />
      </AuthProvider>
    </I18nProvider>
  );
}
