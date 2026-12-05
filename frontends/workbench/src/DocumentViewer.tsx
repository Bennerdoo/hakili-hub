import React, { useEffect, useState } from "react";
import { fetchAuthorizedBlobUrl } from "@hakili/shared";

interface Props {
  evidenceId: string;
  filename: string;
  page: number;
  pageCount: number;
  bbox: number[] | null;
  highlightLabel?: string;
}

export function DocumentViewer({
  evidenceId,
  filename,
  page,
  pageCount,
  bbox,
  highlightLabel,
}: Props) {
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [currentPage, setCurrentPage] = useState(page);

  useEffect(() => {
    setCurrentPage(page);
  }, [page, evidenceId]);

  useEffect(() => {
    let activeUrl: string | null = null;
    let cancelled = false;
    setError(null);
    setImgUrl(null);

    fetchAuthorizedBlobUrl(`/api/workbench/evidence/${evidenceId}/page/${currentPage}.png`)
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        activeUrl = url;
        setImgUrl(url);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });

    return () => {
      cancelled = true;
      if (activeUrl) URL.revokeObjectURL(activeUrl);
    };
  }, [evidenceId, currentPage]);

  const showBox = bbox && bbox.length === 4 && currentPage === page;

  return (
    <div className="rounded border border-line bg-white p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2 text-xs">
        <div>
          <span className="font-semibold text-ink">{filename}</span>
          {highlightLabel && <span className="ml-2 text-muted">— {highlightLabel}</span>}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={currentPage <= 1}
            onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
            className="rounded border border-line px-2 py-0.5 disabled:opacity-40"
          >
            Prev
          </button>
          <span className="tabular-nums text-muted">
            Page {currentPage} / {Math.max(1, pageCount)}
          </span>
          <button
            type="button"
            disabled={currentPage >= pageCount}
            onClick={() => setCurrentPage((p) => Math.min(pageCount, p + 1))}
            className="rounded border border-line px-2 py-0.5 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>

      {error && <p className="text-xs text-red-700">{error}</p>}
      {!error && !imgUrl && <p className="py-12 text-center text-xs text-muted">Loading page preview...</p>}

      {imgUrl && (
        <div className="relative inline-block w-full rounded border border-line bg-gray-100">
          <img src={imgUrl} alt={`${filename} page ${currentPage}`} className="block w-full rounded" />
          {showBox && (
            <div
              style={{
                left: `${bbox[0] * 100}%`,
                top: `${bbox[1] * 100}%`,
                width: `${Math.max(0.04, bbox[2] - bbox[0]) * 100}%`,
                height: `${Math.max(0.025, bbox[3] - bbox[1]) * 100}%`,
              }}
              className="pointer-events-none absolute rounded-sm border-2 border-amber-600 bg-amber-300/25"
              title="Anchored source region"
            />
          )}
        </div>
      )}
    </div>
  );
}
