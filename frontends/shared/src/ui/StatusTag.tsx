import React from "react";

export function StatusTag({ status }: { status: string }) {
  const isAlert =
    status === "SETTLEMENT_DEFAULTED" ||
    status === "UNLICENSED_PRACTICE_TRACK" ||
    status === "OUT_OF_MANDATE_PROPOSED";
  const isDone = status === "CLOSED_RESOLVED" || status === "REFERRED_TO_ADT";

  const cls = isAlert
    ? "border-red-700 bg-red-50 text-red-900"
    : isDone
      ? "border-emerald-700 bg-emerald-50 text-emerald-900"
      : "border-gray-400 bg-gray-100 text-gray-900";

  return (
    <span className={`inline-block rounded border px-1.5 py-0.5 font-mono text-[11px] ${cls}`}>
      {status}
    </span>
  );
}
