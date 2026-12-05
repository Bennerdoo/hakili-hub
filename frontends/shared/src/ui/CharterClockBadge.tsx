import React from "react";

export interface CharterClock {
  label: string;
  target_days: number;
  clock_type: string;
  disclaimer: string;
  due_at: string;
  days_remaining: number;
  overdue: boolean;
}

export function CharterClockBadge({ clock }: { clock: CharterClock }) {
  const cls = clock.overdue
    ? "border-red-700 bg-red-50 text-red-900"
    : "border-gray-300 bg-white text-gray-800";
  const statusText = clock.overdue
    ? `${Math.abs(clock.days_remaining)}d overdue`
    : `${clock.days_remaining}d left`;

  return (
    <div className={`rounded border px-2 py-1 text-xs ${cls}`} title={clock.disclaimer}>
      <div className="font-medium">
        {clock.label} ({clock.target_days}d charter target)
      </div>
      <div className="tabular-nums text-[11px]">{statusText}</div>
    </div>
  );
}
