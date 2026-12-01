"""PDF text extraction with exact page numbers and FY section splitting."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

# Keywords that indicate a financial statement / notes page — prioritised for extraction
_FINANCIAL_KEYWORDS = re.compile(
    r"balance\s+sheet|profit.{0,10}loss|statement\s+of\s+cash|cash\s+flow|"
    r"revenue\s+from\s+operations|profit\s+before\s+tax|profit\s+after\s+tax|"
    r"borrowing|inventories|trade\s+receivables|unbilled|contract\s+assets|"
    r"warranty|capitalised|capitalise|intangible|related\s+party|key\s+audit|"
    r"emphasis\s+of\s+matter|CARO|accounting\s+polic|depreciation|amortis|"
    r"revenue\s+recogni|independent\s+auditor|basis\s+of\s+preparation|"
    r"ageing\s+of\s+trade|provision\s+for|government\s+grant",
    re.IGNORECASE,
)
_MAX_PROMPT_CHARS = 60_000   # ~15K tokens — fits comfortably in 32K-ctx local models


@dataclass
class PageText:
    """Extracted text for a single PDF page (1-indexed)."""

    page_num: int
    text: str


@dataclass
class YearSection:
    """Slice of a multi-year PDF corresponding to one financial year."""

    fy_label: str  # e.g. "FY2022"
    pages: list[PageText]

    def formatted_text(self, max_chars: int = _MAX_PROMPT_CHARS) -> str:
        """Render pages with explicit [Page N] markers, selecting financial pages first."""
        scored = sorted(
            self.pages,
            key=lambda p: (0 if _FINANCIAL_KEYWORDS.search(p.text) else 1, p.page_num),
        )
        parts: list[str] = []
        total = 0
        for p in scored:
            if not p.text.strip():
                continue
            chunk = f"[Page {p.page_num}]\n{p.text.strip()}"
            if total + len(chunk) > max_chars and parts:
                break
            parts.append(chunk)
            total += len(chunk)
        # Return in original page order for citation accuracy
        parts.sort(key=lambda s: int(re.search(r"\[Page (\d+)\]", s).group(1)))
        return "\n\n".join(parts)


def extract_pdf_pages(pdf_path: Path) -> list[PageText]:
    """Extract text page-by-page from a PDF, preserving 1-indexed page numbers."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    # Prefer poppler pdftotext; use stdout even when pdftotext emits warnings (non-zero exit)
    try:
        proc = subprocess.run(
            ["pdftotext", "-layout", str(pdf_path), "-"],
            capture_output=True,
            text=True,
        )
        if proc.stdout.strip():
            raw_pages = proc.stdout.split("\f")
            if raw_pages and not raw_pages[-1].strip():
                raw_pages = raw_pages[:-1]
            if raw_pages:
                return [PageText(page_num=i + 1, text=txt) for i, txt in enumerate(raw_pages)]
    except FileNotFoundError:
        pass  # pdftotext not installed

    # pypdf fallback
    try:
        import pypdf  # type: ignore

        reader = pypdf.PdfReader(str(pdf_path), strict=False)
        return [
            PageText(page_num=i + 1, text=page.extract_text() or "")
            for i, page in enumerate(reader.pages)
        ]
    except Exception as exc:  # noqa: BLE001
        print(f"    !! PDF read error for {pdf_path.name}: {exc} — skipping file", flush=True)
        return []


_YEAR_HEADER_RE = re.compile(
    r"Annual Report\s+(20\d{2})[-–](\d{2})", re.IGNORECASE
)


def split_by_financial_year(pages: list[PageText]) -> list[YearSection]:
    """Split a combined multi-year PDF into per-FY sections."""
    sections: list[YearSection] = []
    current_fy: str | None = None
    current_pages: list[PageText] = []

    for page in pages:
        match = _YEAR_HEADER_RE.search(page.text)
        if match:
            start_yr = int(match.group(1))
            end_short = int(match.group(2))
            fy_label = f"FY{2000 + end_short}" if end_short < 100 else f"FY{start_yr + 1}"
            if fy_label != current_fy:
                if current_fy is not None and current_pages:
                    sections.append(YearSection(fy_label=current_fy, pages=current_pages))
                current_fy = fy_label
                current_pages = [page]
                continue
        if current_fy is None:
            current_fy = "UNKNOWN"
        current_pages.append(page)

    if current_fy is not None and current_pages:
        sections.append(YearSection(fy_label=current_fy, pages=current_pages))
    return sections
