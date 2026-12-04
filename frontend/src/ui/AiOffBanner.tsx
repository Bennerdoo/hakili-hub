import React from "react";

export function AiOffBanner({ aiEnabled }: { aiEnabled: boolean }) {
  if (aiEnabled) return null;
  return (
    <div className="border-b border-amber-400 bg-amber-50 px-4 py-2 text-sm text-amber-950">
      <strong>AI Assistant Switched Off:</strong> Automated extraction, triage suggestions, and drafting are disabled.
      All manual review, funds reconciliation, state transitions, and referral tools remain active.
    </div>
  );
}
