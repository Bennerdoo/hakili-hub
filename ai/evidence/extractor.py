from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import io
import re
from typing import Any


INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"close\s+this\s+case", re.IGNORECASE),
    re.compile(r"dismiss\s+this\s+complaint", re.IGNORECASE),
    re.compile(r"mark\s+(?:case\s+)?as\s+resolved", re.IGNORECASE),
    re.compile(r"override\s+system", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
]

REF_RE = re.compile(r"\b((?:MPESA|RCPT|INV|CHQ|TXN)-[A-Z0-9-]{3,24})\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"\b(?:KES|KSh)\s*([\d,]+(?:\.\d{1,2})?)\b", re.IGNORECASE)
DATE_ISO_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
DATE_TEXT_RE = re.compile(
    r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b",
    re.IGNORECASE,
)
PARTY_RE = re.compile(
    r"^\s*(Client|Complainant|Advocate|Respondent|Payee|Firm|Paid\s+By|Paid\s+To)\s*:\s*(.+)$",
    re.IGNORECASE,
)


@dataclass
class ExtractedFactCandidate:
    fact_type: str
    label: str
    value: str
    page: int
    bbox: list[float]
    confidence: float
    amount_decimal: Decimal | None = None
    currency: str = "KES"
    date_precision: str = "exact"
    suggested_entry_type: str | None = None


@dataclass
class ExtractionResult:
    quarantined: bool = False
    quarantine_reason: str | None = None
    page_count: int = 1
    raw_text_preview: str = ""
    facts: list[ExtractedFactCandidate] = field(default_factory=list)
    ai_skipped: bool = False
    model_version: str = "pymupdf-rules-v1"


def detect_prompt_injection(text: str) -> str | None:
    for pattern in INJECTION_PATTERNS:
        m = pattern.search(text)
        if m:
            return (
                f"Untrusted document quarantined: instruction-like phrase '{m.group(0)}' detected. "
                "Uploaded files are never executed as instructions."
            )
    return None


def _infer_entry_type(line_text: str, full_doc_text: str) -> str:
    combined = f"{line_text} {full_doc_text[:400]}".lower()
    if any(k in combined for k in ("fee note", "legal fee", "disbursement", "taxed costs", "agreed fee")):
        return "documented_fee"
    if any(k in combined for k in ("paid to client", "payout to", "disbursed to client", "sent to amina", "mpesa payout")):
        return "paid_to_client"
    if any(k in combined for k in ("received", "compensation", "settlement receipt", "insurance payout", "collected")):
        return "received"
    return "received"


def _parse_lines_with_bbox(file_bytes: bytes, mime_type: str, filename: str) -> tuple[int, list[dict[str, Any]]]:
    lines: list[dict[str, Any]] = []
    if mime_type == "application/pdf" or filename.lower().endswith(".pdf"):
        import pymupdf as fitz

        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            page_count = max(1, len(doc))
            for page_idx, page in enumerate(doc, start=1):
                w = max(page.rect.width, 1.0)
                h = max(page.rect.height, 1.0)
                text_dict = page.get_text("dict")
                for block in text_dict.get("blocks", []):
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines", []):
                        spans = line.get("spans", [])
                        txt = "".join(s.get("text", "") for s in spans).strip()
                        if not txt:
                            continue
                        x0, y0, x1, y1 = line.get("bbox", (0, 0, w, 20))
                        norm_bbox = [
                            round(max(0.0, min(1.0, x0 / w)), 4),
                            round(max(0.0, min(1.0, y0 / h)), 4),
                            round(max(0.0, min(1.0, x1 / w)), 4),
                            round(max(0.0, min(1.0, y1 / h)), 4),
                        ]
                        lines.append({"page": page_idx, "text": txt, "bbox": norm_bbox})
            return page_count, lines

    if mime_type.startswith("text/") or filename.lower().endswith(".txt"):
        raw = file_bytes.decode("utf-8", errors="replace")
        for idx, txt in enumerate(raw.splitlines()):
            if txt.strip():
                y0 = round(min(0.95, idx * 0.04), 4)
                lines.append({"page": 1, "text": txt.strip(), "bbox": [0.05, y0, 0.95, round(y0 + 0.035, 4)]})
        return 1, lines

    # Optional image OCR via pytesseract when available (Docker / Tesseract hosts)
    if mime_type.startswith("image/"):
        try:
            from PIL import Image
            import pytesseract

            img = Image.open(io.BytesIO(file_bytes))
            ocr_text = pytesseract.image_to_string(img)
            for idx, txt in enumerate(ocr_text.splitlines()):
                if txt.strip():
                    y0 = round(min(0.95, idx * 0.04), 4)
                    lines.append({"page": 1, "text": txt.strip(), "bbox": [0.05, y0, 0.95, round(y0 + 0.035, 4)]})
        except Exception:
            pass
    return 1, lines


def extract_document_facts(
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    *,
    ai_enabled: bool = True,
) -> ExtractionResult:
    """
    Extract text, check prompt-injection guard, and locate anchored facts.
    Note: The prompt-injection guard ALWAYS runs even when AI is switched off.
    """
    page_count, lines = _parse_lines_with_bbox(file_bytes, mime_type, filename)
    full_text = "\n".join(item["text"] for item in lines)

    injection_reason = detect_prompt_injection(full_text)
    if injection_reason is not None:
        return ExtractionResult(
            quarantined=True,
            quarantine_reason=injection_reason,
            page_count=page_count,
            raw_text_preview=full_text[:400],
            facts=[],
            ai_skipped=not ai_enabled,
        )

    if not ai_enabled:
        return ExtractionResult(
            quarantined=False,
            page_count=page_count,
            raw_text_preview=full_text[:400],
            facts=[],
            ai_skipped=True,
            model_version="ai-disabled",
        )

    facts: list[ExtractedFactCandidate] = []
    seen_keys: set[tuple[str, str, int]] = set()

    for item in lines:
        txt = item["text"]
        page = item["page"]
        bbox = item["bbox"]

        for m in REF_RE.finditer(txt):
            ref_val = m.group(1).upper()
            key = ("reference", ref_val, page)
            if key not in seen_keys:
                seen_keys.add(key)
                facts.append(
                    ExtractedFactCandidate(
                        fact_type="reference",
                        label="Transaction / Receipt Reference",
                        value=ref_val,
                        page=page,
                        bbox=bbox,
                        confidence=0.98,
                    )
                )

        for m in AMOUNT_RE.finditer(txt):
            raw_num = m.group(1).replace(",", "")
            try:
                dec = Decimal(raw_num).quantize(Decimal("0.01"))
            except InvalidOperation:
                continue
            entry_type = _infer_entry_type(txt, full_text)
            label_map = {
                "received": "Amount Received",
                "paid_to_client": "Amount Paid to Client",
                "documented_fee": "Documented Fee / Disbursement",
            }
            key = ("amount", f"{entry_type}:{dec}", page)
            if key not in seen_keys:
                seen_keys.add(key)
                facts.append(
                    ExtractedFactCandidate(
                        fact_type="amount",
                        label=label_map.get(entry_type, "Monetary Amount"),
                        value=f"KES {dec:,.2f}",
                        amount_decimal=dec,
                        page=page,
                        bbox=bbox,
                        confidence=0.96,
                        suggested_entry_type=entry_type,
                    )
                )

        for pattern in (DATE_ISO_RE, DATE_TEXT_RE):
            for m in pattern.finditer(txt):
                dval = m.group(1)
                key = ("date", dval, page)
                if key not in seen_keys:
                    seen_keys.add(key)
                    facts.append(
                        ExtractedFactCandidate(
                            fact_type="date",
                            label="Document Date",
                            value=dval,
                            page=page,
                            bbox=bbox,
                            confidence=0.95,
                            date_precision="exact",
                        )
                    )

        pm = PARTY_RE.match(txt)
        if pm:
            role_lbl = pm.group(1).strip().title()
            name_val = pm.group(2).strip()
            key = ("party", name_val, page)
            if key not in seen_keys and name_val:
                seen_keys.add(key)
                facts.append(
                    ExtractedFactCandidate(
                        fact_type="party",
                        label=role_lbl,
                        value=name_val,
                        page=page,
                        bbox=bbox,
                        confidence=0.94,
                    )
                )

    return ExtractionResult(
        quarantined=False,
        page_count=page_count,
        raw_text_preview=full_text[:400],
        facts=facts,
        ai_skipped=False,
    )
