import React, { useState } from "react";
import { AppShell, AuthProvider, I18nProvider, useAuth } from "@hakili/shared";
import { CasePortrait } from "./CasePortrait";
import { RegistryQueue } from "./RegistryQueue";

function WorkbenchRoot() {
  const { loading } = useAuth();
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper text-sm text-muted">
        Connecting to Hakili-hub API...
      </div>
    );
  }

  return (
    <AppShell activePortal="workbench">
      {selectedCaseId ? (
        <CasePortrait caseId={selectedCaseId} onBack={() => setSelectedCaseId(null)} />
      ) : (
        <RegistryQueue onOpenCase={setSelectedCaseId} />
      )}
    </AppShell>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <AuthProvider defaultUsername="counsel2">
        <WorkbenchRoot />
      </AuthProvider>
    </I18nProvider>
  );
}
