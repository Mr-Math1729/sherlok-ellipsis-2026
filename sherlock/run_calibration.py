"""CLI runner for the 45 calibration packs (CAL-001 to CAL-045)."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from .config import SherlockConfig
from .extractor import extract_company_year, load_external_registrations
from .judge import judge_company
from .llm_client import OpenAICompatClient
from .pdf_parser import PageText, extract_pdf_pages, split_by_financial_year
from .peer_mapper import compute_peer_norms, detect_candidates


def load_manifest(manifest_path: Path) -> list[dict[str, str]]:
    with manifest_path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Blacklitt Sherlock on calibration packs.")
    parser.add_argument("--packs", nargs="*", help="Optional subset of pack IDs, e.g. CAL-001 CAL-002")
    parser.add_argument("--dry-run", action="store_true", help="Parse PDFs and external CSVs only (no LLM calls).")
    parser.add_argument("--out", default="calibration_output_filled.csv", help="Output CSV path.")
    args = parser.parse_args()

    cfg = SherlockConfig.from_env()
    manifest = load_manifest(cfg.calibration_dir / "manifest.csv")
    if args.packs:
        wanted = set(args.packs)
        manifest = [row for row in manifest if row["pack_id"] in wanted]

    if args.dry_run:
        for row in manifest:
            pid = row["pack_id"]
            pdf_path = cfg.calibration_dir / pid / "annual_reports_FY2022_to_FY2026.pdf"
            pages = extract_pdf_pages(pdf_path)
            sections = split_by_financial_year(pages)
            ext = load_external_registrations(cfg.calibration_dir / pid)
            print(
                f"{pid} ({row['peer_group']}): {len(pages)} pages, "
                f"{len(sections)} FYs {[s.fy_label for s in sections]}, "
                f"ext_reg_FYs={len(ext)}"
            )
        return

    client = OpenAICompatClient(cfg)
    print(f"[INIT] Model={cfg.model} | BaseURL={cfg.base_url} | Packs={len(manifest)}", flush=True)

    # Stage 1: Extract all company-years
    company_records: dict[str, list[dict[str, Any]]] = {}
    company_meta: dict[str, dict[str, str]] = {}
    company_pages: dict[str, list[PageText]] = {}
    ext_regs: dict[str, dict[str, dict[str, Any]]] = {}

    for row in manifest:
        pid = row["pack_id"]
        cname = row["company_name (fictional)"]
        sector = row["peer_group"]
        pack_dir = cfg.calibration_dir / pid
        pdf_path = pack_dir / "annual_reports_FY2022_to_FY2026.pdf"

        pages = extract_pdf_pages(pdf_path)
        sections = split_by_financial_year(pages)
        company_pages[pid] = pages
        company_meta[pid] = {"company_name": cname, "sector": sector}
        ext_regs[pid] = load_external_registrations(pack_dir)

        years_data: list[dict[str, Any]] = []
        for sec in sections:
            cache_file = cfg.cache_dir / "calibration" / pid / f"{sec.fy_label}.json"
            yd = extract_company_year(client, cname, sector, sec, cache_path=cache_file)
            years_data.append(yd)
        company_records[pid] = years_data
        print(f"[READ] {pid} ({cname}) -> {len(years_data)} years extracted")

    # Stage 2 & 3: Peer mapping & candidate detection
    norms = compute_peer_norms(company_records, ext_regs)
    all_candidates = detect_candidates(company_records, company_meta, ext_regs)
    print(f"[MAP] Computed {len(norms)} subgroup norms, detected {len(all_candidates)} candidate signals", flush=True)
    cands_by_id: dict[str, list[Any]] = {}
    for c in all_candidates:
        cands_by_id.setdefault(c.company_id, []).append(c)

    # Stage 4: Judge each company & write calibration_output_filled.csv
    out_path = Path(args.out)
    fieldnames = [
        "team_id",
        "pack_id",
        "peer_group",
        "flagged (yes / no)",
        "type (peer_deviation / practice_change / none)",
        "what_is_wrong",
        "evidence_file",
        "evidence_location",
    ]
    rows_out: list[dict[str, str]] = []
    for row in manifest:
        pid = row["pack_id"]
        cname = row["company_name (fictional)"]
        sector = row["peer_group"]
        years_data = company_records[pid]
        sg = years_data[-1].get("business_subgroup", "General") if years_data else "General"
        latest_fy = years_data[-1].get("fy", "FY2026") if years_data else "FY2026"
        sg_norms = norms.get((sg, latest_fy), {})

        verdict = judge_company(
            client=client,
            company_id=pid,
            company_name=cname,
            sector=sector,
            years_data=years_data,
            candidates=cands_by_id.get(pid, []),
            peer_norms_summary=sg_norms,
            ext_reg_summary=ext_regs.get(pid),
            pages=company_pages[pid],
        )

        # Save full forensic JSON for presentation / auditability
        verdict_path = cfg.cache_dir / "calibration" / pid / "verdict.json"
        verdict_path.parent.mkdir(parents=True, exist_ok=True)
        verdict_path.write_text(json.dumps(verdict, indent=2), encoding="utf-8")

        flagged_bool = bool(verdict.get("flagged"))
        rows_out.append(
            {
                "team_id": cfg.team_id,
                "pack_id": pid,
                "peer_group": sector,
                "flagged (yes / no)": "yes" if flagged_bool else "no",
                "type (peer_deviation / practice_change / none)": verdict.get("type", "none") if flagged_bool else "none",
                "what_is_wrong": verdict.get("what_is_wrong", "") if flagged_bool else "",
                "evidence_file": "annual_reports_FY2022_to_FY2026.pdf" if flagged_bool else "",
                "evidence_location": verdict.get("evidence_location", "") if flagged_bool else "",
            }
        )
        print(f"[JUDGE] {pid}: flagged={flagged_bool} type={verdict.get('type')} verified={verdict.get('citation_verified')}")

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)
    print(f"Wrote {len(rows_out)} rows to {out_path}")


if __name__ == "__main__":
    main()
