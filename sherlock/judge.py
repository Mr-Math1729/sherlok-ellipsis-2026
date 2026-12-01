"""Stage 4 & 5 (JUDGE & RANK): Evaluate findings, verify citations, and quantify profit impact."""

from __future__ import annotations

import json
import re
from typing import Any

from .llm_client import OpenAICompatClient
from .pdf_parser import PageText
from .peer_mapper import CandidateSignal

JUDGE_SYSTEM_PROMPT = """You are a senior forensic accounting partner at an Indian SEBI-registered investment adviser.
Your job is to separate genuine accounting issues (peer deviations or practice changes that deserve scrutiny) from benign look-alikes that have a sound business explanation.

Rules:
1. Never label any company fraudulent or use accusatory phrases ("materially inflates", "significantly understated"). Frame every finding as a calm, specific inquiry.
2. Construct the STRONGEST legitimate business explanation first. Disclosed M&A, amalgamations, or genuine business-model differences are `plausibly_legitimate` (`flagged`: false).
3. For every flagged issue, cite the exact PDF page number and a verbatim quote from that page that CONTAINS the claimed number or accounting policy (never quote AGM notices, GHG emissions, or secretarial audit boilerplate).
4. Profit-effect arithmetic: NEVER treat a revenue gap directly as profit impact (apply PBT margin or direct cost/provision delta). Keep `profit_effect_working` as a single-line formula whose sign and result match `profit_effect_inr_cr`."""


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


_BOILERPLATE_RE = re.compile(
    r"notice is hereby given|annual general meeting|secretarial audit|greenhouse gas|ghg emissions|director.{0,20}retire by rotation",
    re.IGNORECASE,
)


_PIPELINE_LEAK_RE = re.compile(
    r"signal\s+data|signal\s+analysis|approximated\s+to\s+match|given\s+the\s+ambiguity",
    re.IGNORECASE,
)


def verify_quote_in_pages(
    quote: str,
    pages: list[PageText],
    cited_page: int | None,
    claimed_text: str = "",
) -> tuple[bool, int | None]:
    """Verify that a quoted passage appears in the PDF and is not boilerplate."""
    if not quote or len(quote.strip()) < 12:
        return False, None
    if _BOILERPLATE_RE.search(quote):
        return False, None
    if claimed_text and _PIPELINE_LEAK_RE.search(claimed_text):
        return False, None
    # Require at least one number or accounting keyword in the quote itself
    if not re.search(r"\d", quote) and not re.search(
        r"recogni|warrant|depreciat|capitalis|amortis|receivab|unbilled|related\s+party|advance|provision|inventory|inventories",
        quote,
        re.I,
    ):
        return False, None

    needle = _normalize_ws(quote)
    ordered = sorted(pages, key=lambda p: (0 if p.page_num == cited_page else 1, p.page_num))
    for p in ordered:
        haystack = _normalize_ws(p.text)
        if needle in haystack:
            return True, p.page_num
        if len(needle) > 30 and needle[:30] in haystack:
            return True, p.page_num
    return False, None


def _select_relevant_pages(
    pages: list[PageText],
    candidates: list[CandidateSignal] | None = None,
    pages_by_fy: dict[str, list[PageText]] | None = None,
    max_pages: int = 8,
) -> str:
    """Select financial pages from the candidate FY(s) (or tail pages) with [Page N] markers."""
    target_pages = pages
    if pages_by_fy and candidates:
        fys = [c.fy for c in candidates if c.fy in pages_by_fy]
        if fys:
            target_pages = pages_by_fy[fys[-1]]
    fin_re = re.compile(
        r"balance\s+sheet|profit.{0,10}loss|cash\s+flow|accounting\s+polic|"
        r"related\s+party|warranty|receivable|unbilled|inventories|auditor",
        re.IGNORECASE,
    )
    scored = sorted(target_pages, key=lambda p: (0 if fin_re.search(p.text) else 1, p.page_num))
    chosen = sorted(scored[:max_pages], key=lambda p: p.page_num)
    return "\n\n".join(f"[Page {p.page_num}]\n{p.text.strip()}" for p in chosen if p.text.strip())


def judge_company(
    client: OpenAICompatClient,
    company_id: str,
    company_name: str,
    sector: str,
    years_data: list[dict[str, Any]],
    candidates: list[CandidateSignal],
    peer_norms_summary: dict[str, Any],
    ext_reg_summary: dict[str, Any] | None,
    pages: list[PageText],
    pages_by_fy: dict[str, list[PageText]] | None = None,
) -> dict[str, Any]:
    """Run holistic forensic judgement for one company across all its extracted years."""
    raw_pages_excerpt = _select_relevant_pages(pages, candidates=candidates, pages_by_fy=pages_by_fy, max_pages=8)
    prompt = f"""Company ID: {company_id}
Company Name: {company_name}
Sector: {sector}

1) Extracted 5-year structured profile (policies, financials, auditor, RPTs, directorships, anomalies):
{json.dumps(years_data, indent=2)}

2) Automated candidate signals (peer deviations & practice changes):
{json.dumps([c.__dict__ for c in candidates], indent=2)}

3) Subgroup peer norms:
{json.dumps(peer_norms_summary, indent=2)}

4) External registration data (if Auto):
{json.dumps(ext_reg_summary or {}, indent=2)}

5) Recent Annual Report Pages (use ONLY these [Page N] markers for evidence_page, evidence_location, and evidence_quote):
{raw_pages_excerpt}

Task:
Determine if this company has a material accounting issue (`flagged`: true) or if it is clean / a benign look-alike (`flagged`: false).
Critical rules:
- A benign event (e.g., genuine business model difference, transparent one-off disclosed cleanly, incomplete external portal coverage explaining registration gap) MUST result in `flagged`: false.
- NEVER write "Signal Data" or "Signal Analysis" in `evidence_location`. You MUST cite the actual PDF page from Section 5 above, e.g. `"FY2025, Page 14, Balance Sheet"` or `"FY2026, Page 18, Note 4"`.
- If `flagged` is true, `evidence_page` MUST be an integer page number from `[Page N]` and `evidence_quote` MUST be an exact verbatim line/sentence copied from that page.
- For `practice_change` (e.g. comparative restatement), compare against the company's own prior-year report, NOT a peer median.

Return strict JSON:
{{
  "flagged": true_or_false,
  "type": "peer_deviation" | "practice_change" | "none",
  "financial_year": "e.g. FY2025",
  "accounting_area": "e.g. warranty_provisions, revenue_recognition, rpt_advances",
  "what_is_wrong": "1-2 concise sentences describing what the company does vs peers or its own past (or empty string if not flagged)",
  "peer_norm": "What most subgroup peers do (or prior-year reported treatment for practice_change)",
  "peer_group_used": "Subgroup name and peers",
  "evidence_page": int_or_null,
  "evidence_quote": "Exact verbatim passage copied from [Page N] in Section 5",
  "evidence_location": "e.g. FY2025, Page 14, Balance Sheet (NEVER 'Signal Data')",
  "profit_effect_inr_cr": number_or_null,
  "profit_effect_working": "Step-by-step arithmetic showing profit impact in INR Cr",
  "strongest_legitimate_explanation": "Best business explanation for the difference, and why accepted or rejected",
  "verdict": "needs_scrutiny" | "plausibly_legitimate",
  "question_for_management": "One sharp, non-accusatory question for management",
  "confidence": "low" | "medium" | "high"
}}"""

    result = client.chat_json(JUDGE_SYSTEM_PROMPT, prompt)

    # Anti-hallucination citation guard
    if result.get("flagged"):
        quote = result.get("evidence_quote") or ""
        cited_page = result.get("evidence_page")
        fy_pages = (pages_by_fy or {}).get(result.get("financial_year") or "", pages)
        claimed = f"{result.get('what_is_wrong', '')} {result.get('profit_effect_working', '')}"
        verified, actual_page = verify_quote_in_pages(quote, fy_pages, cited_page, claimed_text=claimed)
        result["citation_verified"] = verified
        if verified and actual_page is not None:
            result["evidence_page"] = actual_page
    else:
        result["citation_verified"] = True

    return result
