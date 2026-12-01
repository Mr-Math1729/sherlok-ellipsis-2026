"""CLI runner for the 213-company NSE universe (real filings -> findings_template.csv)."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

from .config import SherlockConfig
from .extractor import extract_company_year, normalize_financials_to_crore
from .judge import judge_company
from .llm_client import OpenAICompatClient
from .pdf_parser import PageText, YearSection, extract_pdf_pages
from .peer_mapper import _to_float, compute_peer_norms, detect_candidates


def load_universe(csv_path: Path, sector_filter: str | None = None) -> list[dict[str, str]]:
    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if sector_filter:
        rows = [r for r in rows if r["sector"].lower() == sector_filter.lower()]
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Blacklitt Sherlock on real company filings.")
    parser.add_argument("--filings-dir", default="real_filings", help="Directory: real_filings/<SECTOR>/<NSE_SYMBOL>/*.pdf")
    parser.add_argument("--sector", choices=["Realty", "Auto", "Capital Goods"], help="Optional single sector")
    parser.add_argument("--out", default="findings_filled.csv", help="Output CSV matching findings_template.csv")
    args = parser.parse_args()

    cfg = SherlockConfig.from_env()
    universe = load_universe(
        cfg.case_pack_dir / "company_universe.csv"
        if (cfg.case_pack_dir / "company_universe.csv").exists()
        else Path("company_universe.csv"),
        args.sector,
    )
    filings_root = Path(args.filings_dir)
    client = OpenAICompatClient(cfg)

    company_records: dict[str, list[dict[str, Any]]] = {}
    company_meta: dict[str, dict[str, str]] = {}
    company_pages: dict[str, list[PageText]] = {}
    company_pages_by_fy: dict[str, dict[str, list[PageText]]] = {}
    doc_names: dict[tuple[str, str], str] = {}

    for row in universe:
        sym = row["nse_symbol"]
        sector = row["sector"]
        cname = row["company_name"]
        comp_dir = filings_root / sector / sym
        if not comp_dir.exists():
            continue
        pdfs = sorted(comp_dir.glob("*.pdf"))
        if not pdfs:
            continue

        company_meta[sym] = {"company_name": cname, "sector": sector, "nse_symbol": sym}
        company_pages[sym] = []
        company_pages_by_fy[sym] = {}
        years_data: list[dict[str, Any]] = []
        for pdf in pdfs:
            fy_label = pdf.stem
            doc_names[(sym, fy_label)] = f"Annual Report {fy_label}"
            pages_cache = cfg.cache_dir / "universe" / sector / sym / f"{fy_label}.pages.json"
            if pages_cache.exists():
                raw_pages = json.loads(pages_cache.read_text(encoding="utf-8"))
                pages = [PageText(page_num=p["page_num"], text=p["text"]) for p in raw_pages]
            else:
                pages = extract_pdf_pages(pdf)
                if pages:
                    pages_cache.parent.mkdir(parents=True, exist_ok=True)
                    pages_cache.write_text(
                        json.dumps([{"page_num": p.page_num, "text": p.text} for p in pages]),
                        encoding="utf-8",
                    )
            if not pages:
                print(f"  [SKIP] {pdf.name} — could not extract text", flush=True)
                continue
            company_pages[sym].extend(pages)
            company_pages_by_fy[sym][fy_label] = pages
            sec = YearSection(fy_label=fy_label, pages=pages)
            cache_file = cfg.cache_dir / "universe" / sector / sym / f"{fy_label}.json"
            yd = normalize_financials_to_crore(extract_company_year(client, cname, sector, sec, cache_path=cache_file))
            years_data.append(yd)
        company_records[sym] = years_data
        print(f"[READ] {sym} ({cname}) -> {len(years_data)} filings", flush=True)

    if not company_records:
        print(f"No PDFs found under {filings_root}/<Sector>/<NSE_SYMBOL>/*.pdf. Place public filings there first.")
        return

    norms = compute_peer_norms(company_records)
    dropped: list[dict[str, Any]] = []
    all_candidates = detect_candidates(company_records, company_meta, dropped_out=dropped)
    print(
        f"[MAP] Computed {len(norms)} subgroup norms, detected {len(all_candidates)} candidate signals "
        f"(dropped {len(dropped)} unit/scope artifacts)",
        flush=True,
    )
    cands_by_sym: dict[str, list[Any]] = {}
    for c in all_candidates:
        cands_by_sym.setdefault(c.company_id, []).append(c)

    # Judge and rank top 10 per sector by |profit_effect_inr_cr|
    by_sector: dict[str, list[dict[str, Any]]] = {}
    total_cos = len(company_records)
    for idx, (sym, years_data) in enumerate(company_records.items(), start=1):
        meta = company_meta[sym]
        sector = meta["sector"]
        sg = years_data[-1].get("business_subgroup", "General") if years_data else "General"
        latest_fy = years_data[-1].get("fy", "") if years_data else ""
        verdict_cache = cfg.cache_dir / "universe" / sector / sym / "verdict.json"

        if verdict_cache.exists():
            verdict = json.loads(verdict_cache.read_text(encoding="utf-8"))
            print(
                f"[JUDGE {idx}/{total_cos}] {sym} (CACHE) -> flagged={verdict.get('flagged')} "
                f"type={verdict.get('type')} verified={verdict.get('citation_verified')}",
                flush=True,
            )
        else:
            cands = cands_by_sym.get(sym, [])
            print(
                f"[JUDGE {idx}/{total_cos}] {sym} ({meta['company_name']}) | subgroup={sg} | candidates={len(cands)}",
                flush=True,
            )
            try:
                verdict = judge_company(
                    client=client,
                    company_id=sym,
                    company_name=meta["company_name"],
                    sector=sector,
                    years_data=years_data,
                    candidates=cands,
                    peer_norms_summary=norms.get((sg, latest_fy), {}),
                    ext_reg_summary=None,
                    pages=company_pages[sym],
                    pages_by_fy=company_pages_by_fy[sym],
                )
                verdict_cache.parent.mkdir(parents=True, exist_ok=True)
                verdict_cache.write_text(json.dumps(verdict, indent=2), encoding="utf-8")
                print(
                    f"  [VERDICT] {sym}: flagged={verdict.get('flagged')} type={verdict.get('type')} "
                    f"verified={verdict.get('citation_verified')} loc={verdict.get('evidence_location')}",
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001
                print(f"  !! [JUDGE ERROR] {sym}: {exc} — skipping", flush=True)
                continue

        if verdict.get("flagged") and verdict.get("citation_verified", True):
            fy_cited = verdict.get("financial_year") or latest_fy
            pbt_val = None
            for yd in years_data:
                if yd.get("fy") == fy_cited:
                    pbt_val = _to_float((yd.get("financials_inr_cr") or {}).get("pbt"))
                    break
            eff = _to_float(verdict.get("profit_effect_inr_cr")) or 0.0
            verdict["_meta"] = meta
            verdict["_doc"] = doc_names.get((sym, fy_cited), f"Annual Report {fy_cited}")
            verdict["_materiality"] = abs(eff) / max(abs(pbt_val or 0.0), 10.0)
            by_sector.setdefault(sector, []).append(verdict)
        elif verdict.get("flagged") and not verdict.get("citation_verified", True):
            dropped.append({
                "company_id": sym, "company_name": meta["company_name"], "sector": sector,
                "fy": verdict.get("financial_year", ""), "area": verdict.get("accounting_area", ""),
                "reason": "unverified_or_boilerplate_citation",
                "details": str(verdict.get("evidence_quote", ""))[:120],
            })

    fieldnames = [
        "team_id", "sector", "finding_no", "company_name", "nse_symbol",
        "financial_year", "accounting_area", "finding_type",
        "what_the_company_does", "peer_norm", "peer_group_used", "evidence_document",
        "evidence_page", "evidence_quote", "profit_effect_inr_cr", "profit_effect_working",
        "strongest_legitimate_explanation", "verdict",
        "question_for_management", "confidence",
    ]
    rows_out: list[dict[str, Any]] = []
    for sector, items in by_sector.items():
        # Rank by materiality relative to PBT, and cap comparative restatements at 3 so peer_deviations appear
        items.sort(key=lambda x: x.get("_materiality", 0.0), reverse=True)
        selected: list[dict[str, Any]] = []
        restatement_count = 0
        for item in items:
            area = item.get("accounting_area", "")
            if area.startswith("comparative_restatement_"):
                if restatement_count >= 3:
                    continue
                restatement_count += 1
            selected.append(item)
            if len(selected) >= 10:
                break

        for idx, item in enumerate(selected, start=1):
            meta = item["_meta"]
            working = re.sub(r"\s+", " ", str(item.get("profit_effect_working") or "")).strip()
            rows_out.append({
                "team_id": cfg.team_id,
                "sector": sector,
                "finding_no": idx,
                "company_name": meta["company_name"],
                "nse_symbol": meta["nse_symbol"],
                "financial_year": item.get("financial_year", ""),
                "accounting_area": item.get("accounting_area", ""),
                "finding_type": item.get("type", ""),
                "what_the_company_does": item.get("what_is_wrong", ""),
                "peer_norm": item.get("peer_norm", ""),
                "peer_group_used": item.get("peer_group_used", ""),
                "evidence_document": item.get("_doc", ""),
                "evidence_page": item.get("evidence_page", ""),
                "evidence_quote": item.get("evidence_quote", ""),
                "profit_effect_inr_cr": item.get("profit_effect_inr_cr", ""),
                "profit_effect_working": working,
                "strongest_legitimate_explanation": item.get("strongest_legitimate_explanation", ""),
                "verdict": item.get("verdict", ""),
                "question_for_management": item.get("question_for_management", ""),
                "confidence": item.get("confidence", ""),
            })

    with Path(args.out).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)
    print(f"Wrote {len(rows_out)} ranked findings to {args.out}", flush=True)

    dropped_path = Path(args.out).with_name("dropped_findings.csv")
    if dropped:
        with dropped_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["company_id", "company_name", "sector", "fy", "area", "reason", "details"])
            writer.writeheader()
            writer.writerows(dropped)
        print(f"Wrote {len(dropped)} dropped candidates to {dropped_path}", flush=True)


if __name__ == "__main__":
    main()
