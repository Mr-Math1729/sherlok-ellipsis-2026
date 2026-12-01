"""Stage 2 & 3 (MAP & COMPARE): Peer grouping, norms, deviations, and practice changes."""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from typing import Any


@dataclass
class CandidateSignal:
    """A quantitative or structural anomaly to be judged by the LLM."""

    company_id: str
    company_name: str
    sector: str
    subgroup: str
    fy: str
    signal_type: str  # "peer_deviation" or "practice_change"
    accounting_area: str
    metric_name: str
    company_value: Any
    peer_median: Any
    peer_iqr: Any
    peer_group_members: list[str]
    details: str
    raw_evidence: list[dict[str, Any]] = field(default_factory=list)


def normalize_entity_name(name: str) -> str:
    """Normalize Indian corporate entity names for fuzzy cross-section matching."""
    s = name.upper()
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    for suffix in ("PRIVATE LIMITED", "PVT LTD", "LIMITED", "LTD", "LLP", "PRIVATE", "PVT"):
        s = re.sub(rf"\b{suffix}\b", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _to_float(val: Any) -> float | None:
    """Safely coerce LLM-extracted numeric values (which may be strings like '1,234.5' or 'null')."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.replace(",", "").strip()
        if not cleaned or cleaned.lower() in {"null", "none", "n/a", "na", "-"}:
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _safe_div(num: Any, den: Any, scale: float = 1.0) -> float | None:
    n = _to_float(num)
    d = _to_float(den)
    if n is None or d is None or d == 0:
        return None
    return (n / d) * scale


def compute_ratios(year_data: dict[str, Any], ext_reg: dict[str, Any] | None = None) -> dict[str, float | None]:
    """Compute standardized forensic accounting ratios for one company-year."""
    fin = year_data.get("financials_inr_cr") or {}
    ops = year_data.get("operational_metrics") or {}
    rev = _to_float(fin.get("revenue"))
    pat = _to_float(fin.get("pat"))
    inv = _to_float(fin.get("inventories"))
    assets = _to_float(fin.get("total_assets"))

    ratios: dict[str, float | None] = {
        "warranty_pct_rev": _safe_div(fin.get("warranty_provision_closing"), rev, 100.0),
        "warranty_exp_pct_rev": _safe_div(fin.get("warranty_expense"), rev, 100.0),
        "cap_dev_pct_rev": _safe_div(fin.get("capitalised_dev_costs_or_intangibles_addition"), rev, 100.0),
        "unbilled_days": _safe_div(fin.get("unbilled_revenue_or_contract_assets"), rev, 365.0),
        "receivable_days": _safe_div(fin.get("trade_receivables"), rev, 365.0),
        "inventory_days": _safe_div(inv, rev, 365.0),
        "advances_pct_rev": _safe_div(fin.get("customer_or_mobilisation_advances"), rev, 100.0),
        "interest_cap_pct_inv": _safe_div(fin.get("interest_capitalised"), inv, 100.0),
        "rpt_advances_pct_assets": _safe_div(fin.get("rpt_loans_and_advances"), assets, 100.0),
        "cfo_to_pat": _safe_div(fin.get("cfo"), pat, 1.0) if pat and pat > 0 else None,
        "depr_pct_assets": _safe_div(fin.get("depreciation_and_amortisation"), assets, 100.0),
    }

    vehicles = _to_float(ops.get("vehicles_sold_units"))
    if ext_reg and vehicles and ext_reg.get("reported_months", 0) >= 6:
        annualised_reg = ext_reg["units"] * (12.0 / ext_reg["reported_months"])
        ratios["dispatch_to_reg_ratio"] = _safe_div(vehicles, annualised_reg, 1.0)
    return ratios


def compute_peer_norms(
    company_records: dict[str, list[dict[str, Any]]],
    ext_regs: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> dict[tuple[str, str], dict[str, dict[str, float]]]:
    """Compute median & IQR per (subgroup, metric) for the latest available year (and all years)."""
    # Group by (subgroup, fy)
    grouped: dict[tuple[str, str], dict[str, list[float]]] = {}
    for cid, years in company_records.items():
        for yd in years:
            subgroup = yd.get("business_subgroup") or "General"
            fy = yd.get("fy") or "UNKNOWN"
            ext = (ext_regs or {}).get(cid, {}).get(fy)
            ratios = compute_ratios(yd, ext)
            bucket = grouped.setdefault((subgroup, fy), {})
            for m, val in ratios.items():
                if val is not None:
                    bucket.setdefault(m, []).append(val)

    norms: dict[tuple[str, str], dict[str, dict[str, float]]] = {}
    for key, metrics in grouped.items():
        norms[key] = {}
        for m, vals in metrics.items():
            if len(vals) < 3:
                continue
            s = sorted(vals)
            med = statistics.median(s)
            q1 = s[len(s) // 4]
            q3 = s[(3 * len(s)) // 4]
            norms[key][m] = {
                "median": round(med, 3),
                "q1": round(q1, 3),
                "q3": round(q3, 3),
                "iqr": round(max(q3 - q1, 1e-6), 3),
                "n": len(s),
            }
    return norms


def _is_scale_artifact(a: float, b: float, tol: float = 0.025) -> bool:
    """Return True if a/b is a power-of-10 factor or >4x extreme ratio (unit/scope mismatch)."""
    if a == 0 or b == 0:
        return False
    ratio = abs(a / b)
    if ratio > 4.0 or ratio < 0.25:
        return True
    for factor in (0.001, 0.01, 0.1, 10.0, 100.0, 1000.0):
        if abs(ratio - factor) / factor <= tol:
            return True
    return False


def detect_candidates(
    company_records: dict[str, list[dict[str, Any]]],
    company_meta: dict[str, dict[str, str]],
    ext_regs: dict[str, dict[str, dict[str, Any]]] | None = None,
    dropped_out: list[dict[str, Any]] | None = None,
) -> list[CandidateSignal]:
    """Generate candidate peer deviations and practice changes for LLM judgement."""
    norms = compute_peer_norms(company_records, ext_regs)
    candidates: list[CandidateSignal] = []

    # Map subgroup -> list of company names
    subgroup_members: dict[str, list[str]] = {}
    for cid, years in company_records.items():
        if years:
            sg = years[-1].get("business_subgroup") or "General"
            subgroup_members.setdefault(sg, []).append(company_meta[cid]["company_name"])

    for cid, years in company_records.items():
        years_sorted = sorted(years, key=lambda y: y.get("fy") or "")
        cname = company_meta[cid]["company_name"]
        sector = company_meta[cid]["sector"]

        # 1. Practice changes over time (comparatives, auditor changes, ratio jumps)
        for i in range(1, len(years_sorted)):
            prev_y = years_sorted[i - 1]
            curr_y = years_sorted[i]
            sg = curr_y.get("business_subgroup") or "General"
            curr_fy = curr_y.get("fy") or ""
            prev_fy = prev_y.get("fy") or ""

            # Check comparative restatements (filtering out unit/scale and scope artifacts)
            prev_scope = (prev_y.get("statement_scope") or "").strip().lower()
            curr_scope = (curr_y.get("statement_scope") or "").strip().lower()
            comp = curr_y.get("prior_year_comparatives_in_this_report") or {}
            prev_fin = prev_y.get("financials_inr_cr") or {}
            for field_name in ("revenue", "pat", "trade_receivables", "inventories"):
                c_val = _to_float(comp.get(field_name))
                p_val = _to_float(prev_fin.get(field_name))
                if c_val is not None and p_val is not None and abs(c_val - p_val) > max(1.0, 0.02 * abs(p_val)):
                    if prev_scope and curr_scope and prev_scope != curr_scope:
                        if dropped_out is not None:
                            dropped_out.append({
                                "company_id": cid, "company_name": cname, "sector": sector,
                                "fy": curr_fy, "area": f"comparative_restatement_{field_name}",
                                "reason": f"scope_mismatch ({prev_scope} vs {curr_scope})",
                                "details": f"{c_val} vs {p_val}",
                            })
                        continue
                    if _is_scale_artifact(c_val, p_val):
                        if dropped_out is not None:
                            dropped_out.append({
                                "company_id": cid, "company_name": cname, "sector": sector,
                                "fy": curr_fy, "area": f"comparative_restatement_{field_name}",
                                "reason": "unit_scale_10x_100x_artifact",
                                "details": f"{c_val} vs {p_val}",
                            })
                        continue
                    candidates.append(
                        CandidateSignal(
                            company_id=cid,
                            company_name=cname,
                            sector=sector,
                            subgroup=sg,
                            fy=curr_fy,
                            signal_type="practice_change",
                            accounting_area=f"comparative_restatement_{field_name}",
                            metric_name=field_name,
                            company_value=c_val,
                            peer_median=None,
                            peer_iqr=None,
                            peer_group_members=subgroup_members.get(sg, []),
                            details=(
                                f"PRACTICE CHANGE (comparative restatement vs own prior report, NOT peer median): "
                                f"In {curr_fy} report, prior-year ({prev_fy}) comparative for {field_name} "
                                f"is {c_val} Cr vs {p_val} Cr originally reported in {prev_fy}'s own report."
                            ),
                        )
                    )

            # Check auditor change
            prev_aud = (prev_y.get("auditor") or {}).get("firm_name")
            curr_aud = (curr_y.get("auditor") or {}).get("firm_name")
            if prev_aud and curr_aud and normalize_entity_name(prev_aud) != normalize_entity_name(curr_aud):
                candidates.append(
                    CandidateSignal(
                        company_id=cid,
                        company_name=cname,
                        sector=sector,
                        subgroup=sg,
                        fy=curr_fy,
                        signal_type="practice_change",
                        accounting_area="auditor_change",
                        metric_name="auditor_firm",
                        company_value=curr_aud,
                        peer_median=None,
                        peer_iqr=None,
                        peer_group_members=subgroup_members.get(sg, []),
                        details=f"Statutory auditor changed from '{prev_aud}' ({prev_fy}) to '{curr_aud}' ({curr_fy}).",
                    )
                )

        # Metrics where only abnormally LOW values are aggressive (profit-inflating),
        # and metrics where only abnormally HIGH values are aggressive.
        low_is_aggressive = {"cfo_to_pat", "depr_pct_assets", "warranty_pct_rev", "warranty_exp_pct_rev"}
        high_is_aggressive = {
            "cap_dev_pct_rev",
            "unbilled_days",
            "receivable_days",
            "inventory_days",
            "interest_cap_pct_inv",
            "rpt_advances_pct_assets",
            "dispatch_to_reg_ratio",
        }

        # 2. Peer deviations in latest year (or prior year)
        for yd in years_sorted[-2:]:
            sg = yd.get("business_subgroup") or "General"
            fy = yd.get("fy") or ""
            ext = (ext_regs or {}).get(cid, {}).get(fy)
            ratios = compute_ratios(yd, ext)
            sg_norms = norms.get((sg, fy), {})

            for m, val in ratios.items():
                if val is None or m not in sg_norms:
                    continue
                stat = sg_norms[m]
                med = stat["median"]
                iqr = stat["iqr"]
                if m in low_is_aggressive:
                    is_outlier = (med - val) > 1.5 * iqr and (med - val) > 0.25 * abs(med or 1.0)
                elif m in high_is_aggressive:
                    is_outlier = (val - med) > 1.5 * iqr and (val - med) > 0.25 * abs(med or 1.0)
                else:
                    dist = abs(val - med)
                    is_outlier = dist > 1.5 * iqr and dist > 0.25 * abs(med or 1.0)

                if is_outlier:
                    candidates.append(
                        CandidateSignal(
                            company_id=cid,
                            company_name=cname,
                            sector=sector,
                            subgroup=sg,
                            fy=fy,
                            signal_type="peer_deviation",
                            accounting_area=m,
                            metric_name=m,
                            company_value=round(val, 3),
                            peer_median=med,
                            peer_iqr=iqr,
                            peer_group_members=subgroup_members.get(sg, []),
                            details=(
                                f"{m} is {val:.2f} vs subgroup '{sg}' median {med:.2f} "
                                f"(IQR {iqr:.2f}, n={stat['n']}) in {fy}."
                            ),
                        )
                    )

    return candidates
