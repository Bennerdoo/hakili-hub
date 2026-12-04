import React, { useState } from "react";
import { CasePortrait } from "./CasePortrait";
import { RegistryQueue } from "./RegistryQueue";

export function WorkbenchPage() {
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);

  if (selectedCaseId) {
    return <CasePortrait caseId={selectedCaseId} onBack={() => setSelectedCaseId(null)} />;
  }
  return <RegistryQueue onOpenCase={setSelectedCaseId} />;
}
