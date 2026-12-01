"""Stage 1 (READ): Extract structured accounting profiles from annual reports."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .llm_client import OpenAICompatClient
from .pdf_parser import YearSection

SECTOR_FOCUS_AREAS = {
    "Realty": [
        "Timing of revenue recognition (over time / POCM vs completion / handover)",
        "Joint development agreements (JDAs) and revenue/asset gross-up vs net",
        "Interest capitalised into inventory / borrowing costs",
        "Inventory valuation, write-downs, and NRV",
        "Customer advances, contract liabilities, and land advances (esp. to related parties)",
    ],
    "Auto": [
        "Capitalised development costs / R&D intangibles vs expensing",
        "Warranty provisions (% of revenue / per vehicle)",
        "Dealer incentives, discounts, and marketing netted from revenue vs shown in expenses",
        "Tooling, dies, and PPE/intangible useful lives",
        "Government incentives (PLI / state subsidies) recognition timing",
        "Inventory at plants vs channel / dispatch vs retail registrations",
    ],
    "Capital Goods": [
        "Contract revenue recognition & cost-to-complete estimates",
        "Unbilled revenue / contract assets & billing milestones",
        "Claims, variations, and liquidated damages recognised in revenue",
        "Mobilisation advances and customer advances",
        "Slow-moving receivables, retention money, and ECL/bad-debt provisioning",
    ],
}

EXTRACTION_SYSTEM_PROMPT = """You are a senior forensic accounting analyst reviewing Indian Ind AS annual reports.
Extract exact figures, accounting policies, auditor remarks, and related-party details into strict JSON.
Rules:
1. Every policy or qualitative claim MUST include the exact PDF page number (from [Page N]) and a concise verbatim quote (1-2 sentences, max ~35 words) from that page.
2. Never invent numbers or quotes. Use null if a field is not disclosed.
3. Preserve all monetary figures in INR crore.
4. Return compact, valid JSON only (no markdown, no commentary)."""


def build_extraction_prompt(
    company_name: str,
    sector: str,
    year_section: YearSection,
) -> str:
    """Build the user prompt for extracting one financial year's structured data."""
    areas = "\n".join(f"- {a}" for a in SECTOR_FOCUS_AREAS.get(sector, []))
    return f"""Company: {company_name}
Sector: {sector}
Financial Year: {year_section.fy_label}

Key sector accounting areas to inspect:
{areas}

Also inspect cross-sector areas:
- Auditor opinion, Key Audit Matters (KAM), Emphasis of Matter (EoM), CARO remarks, auditor changes
- Related party transactions (loans, advances, guarantees, sales/purchases) and directors' other directorships
- Cash flow from operations (CFO) vs Profit Before Tax (PBT) / PAT
- Prior-year comparative figures shown in this report (to check against prior report)

Return a JSON object with this exact schema:
{{
  "company_name": "{company_name}",
  "fy": "{year_section.fy_label}",
  "statement_scope": "Consolidated | Standalone",
  "reporting_unit": "INR Crore | INR Lakh | INR Million",
  "business_subgroup": "short label e.g. Auto OEM - Passenger Vehicles | Auto OEM - Two Wheelers | Auto Components | Residential Developer | Commercial Office/REIT | EPC Contractor | Industrial Equipment",
  "operational_metrics": {{
    "vehicles_sold_units": number_or_null,
    "other_volume_metric": string_or_null
  }},
  "financials_inr_cr": {{
    "revenue": number_or_null,
    "pbt": number_or_null,
    "pat": number_or_null,
    "cfo": number_or_null,
    "total_assets": number_or_null,
    "inventories": number_or_null,
    "trade_receivables": number_or_null,
    "unbilled_revenue_or_contract_assets": number_or_null,
    "customer_or_mobilisation_advances": number_or_null,
    "capitalised_dev_costs_or_intangibles_addition": number_or_null,
    "interest_capitalised": number_or_null,
    "warranty_provision_closing": number_or_null,
    "warranty_expense": number_or_null,
    "depreciation_and_amortisation": number_or_null,
    "rpt_loans_and_advances": number_or_null
  }},
  "prior_year_comparatives_in_this_report": {{
    "prior_fy": string_or_null,
    "revenue": number_or_null,
    "pat": number_or_null,
    "trade_receivables": number_or_null,
    "inventories": number_or_null
  }},
  "auditor": {{
    "firm_name": string_or_null,
    "opinion": string_or_null,
    "kam_topics": [string],
    "eom_or_caro_flags": [string],
    "page": int_or_null
  }},
  "accounting_policies": [
    {{
      "area": string,
      "summary": string,
      "page": int,
      "verbatim_quote": string
    }}
  ],
  "related_parties_and_directorships": [
    {{
      "entity_name": string,
      "relationship_or_director": string,
      "transaction_or_note": string,
      "amount_inr_cr": number_or_null,
      "page": int
    }}
  ],
  "anomalies_noticed_in_this_year": [
    {{
      "area": string,
      "description": string,
      "page": int,
      "verbatim_quote": string
    }}
  ]
}}

Report text:
{year_section.formatted_text()}"""


def extract_company_year(
    client: OpenAICompatClient,
    company_name: str,
    sector: str,
    year_section: YearSection,
    cache_path: Path | None = None,
) -> dict[str, Any]:
    """Extract structured JSON for one company-year, using disk cache if available."""
    if cache_path and cache_path.exists():
        print(f"  [CACHE] {company_name} {year_section.fy_label}", flush=True)
        return json.loads(cache_path.read_text(encoding="utf-8"))

    print(f"  [EXTRACT] {company_name} {year_section.fy_label} ({len(year_section.pages)} pages)", flush=True)
    prompt = build_extraction_prompt(company_name, sector, year_section)
    data = client.chat_json(EXTRACTION_SYSTEM_PROMPT, prompt)
    data = normalize_financials_to_crore(data)

    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def normalize_financials_to_crore(data: dict[str, Any]) -> dict[str, Any]:
    """Convert extracted financials from INR Lakh or INR Million to INR Crore when tagged."""
    unit = (data.get("reporting_unit") or "").lower()
    divisor = 1.0
    if "lakh" in unit:
        divisor = 100.0
    elif "million" in unit:
        divisor = 10.0
    if divisor == 1.0:
        return data

    for block_key in ("financials_inr_cr", "prior_year_comparatives_in_this_report"):
        block = data.get(block_key)
        if isinstance(block, dict):
            for k, v in block.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    block[k] = round(v / divisor, 2)
    data["reporting_unit"] = "INR Crore"
    return data


def load_external_registrations(pack_dir: Path) -> dict[str, dict[str, Any]]:
    """Aggregate Auto external/registrations_monthly.csv by financial year (Apr-Mar)."""
    reg_file = pack_dir / "external" / "registrations_monthly.csv"
    if not reg_file.exists():
        return {}

    fy_totals: dict[str, dict[str, Any]] = {}
    month_map = {
        "Apr": 4, "May": 5, "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9,
        "Oct": 10, "Nov": 11, "Dec": 12, "Jan": 1, "Feb": 2, "Mar": 3,
    }
    with reg_file.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            month_str = (row.get("month") or "").strip()
            val_str = (row.get("new_registrations_units") or "").strip()
            if "-" not in month_str:
                continue
            m_abbr, yr_str = month_str.split("-", 1)
            m_num = month_map.get(m_abbr)
            if not m_num:
                continue
            yr = int(yr_str)
            fy = f"FY{yr + 1}" if m_num >= 4 else f"FY{yr}"
            bucket = fy_totals.setdefault(fy, {"reported_months": 0, "missing_months": 0, "units": 0})
            if val_str:
                bucket["reported_months"] += 1
                bucket["units"] += int(float(val_str))
            else:
                bucket["missing_months"] += 1
    return fy_totals
