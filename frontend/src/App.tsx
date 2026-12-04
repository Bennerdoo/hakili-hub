import React, { useState } from "react";
import { AdvocatePortal } from "./portals/advocate/AdvocatePortal";
import { MwananchiPortal } from "./portals/mwananchi/MwananchiPortal";
import { OversightPortal } from "./portals/oversight/OversightPortal";
import { WorkbenchPage } from "./portals/workbench/WorkbenchPage";
import { AppShell, PortalRoute } from "./shell/AppShell";
import { AuthProvider, useAuth } from "./shell/auth";
import { I18nProvider } from "./shell/i18n";

function MainRouter() {
  const [route, setRoute] = useState<PortalRoute>("/workbench");
  const { loading } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper text-sm text-muted">
        Connecting to Hakili-hub API...
      </div>
    );
  }

  return (
    <AppShell activeRoute={route} onNavigate={setRoute}>
      {route === "/workbench" && <WorkbenchPage />}
      {route === "/mwananchi" && <MwananchiPortal />}
      {route === "/advocate" && <AdvocatePortal />}
      {route === "/oversight" && <OversightPortal />}
    </AppShell>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <AuthProvider>
        <MainRouter />
      </AuthProvider>
    </I18nProvider>
  );
}
