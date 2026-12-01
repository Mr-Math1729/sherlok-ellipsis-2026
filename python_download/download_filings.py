#!/usr/bin/env python3
"""
download_filings.py
Download annual reports for the Blacklitt case universe from NSE and arrange as:

    real_filings/
      Realty/DLF/FY2025.pdf
      Auto/BAJAJ-AUTO/FY2025.pdf
      Capital Goods/ABB/FY2025.pdf

Source: NSE's annual-reports endpoint, keyed on the NSE symbol, so no BSE
scrip-code mapping is needed. Companies/years NSE does not have are written
to missing_filings.csv so you can fill them in by hand (company IR page / BSE).

Setup:
    pip install requests pandas
    pip install curl_cffi        # optional but recommended, helps with NSE blocking

Usage:
    python download_filings.py                          # all sectors, FY2022-FY2026
    python download_filings.py --years 2025 2026        # only FY2025 and FY2026
    python download_filings.py --sector Realty         # one sector
    python download_filings.py --symbols DLF ABB       # specific symbols
    python download_filings.py --limit 5               # test on the first 5 companies

Run it from your own machine (an Indian residential/office connection works best).
It is resumable: files already downloaded are skipped.

Public data only. Keep downloaded material and any findings confidential, per the case rules.
"""

import argparse
import csv
import hashlib
import io
import re
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

try:  # browser-like TLS fingerprint; NSE (Akamai) blocks plain requests more often
    from curl_cffi import requests as http
    IMPERSONATE = {"impersonate": "chrome"}
    CLIENT = "curl_cffi"
except ImportError:
    import requests as http
    IMPERSONATE = {}
    CLIENT = "requests"

NSE_HOME = "https://www.nseindia.com"
NSE_AR_API = NSE_HOME + "/api/annual-reports"
NSE_AR_PAGE = NSE_HOME + "/companies-listing/corporate-filings-annual-reports"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": NSE_AR_PAGE,
}


# --------------------------------------------------------------------------- #
# HTTP helpers
# --------------------------------------------------------------------------- #
class Nse:
    def __init__(self, delay: float):
        self.delay = delay
        self.s = None
        self._new_session()

    def _new_session(self):
        self.s = http.Session(**IMPERSONATE) if IMPERSONATE else http.Session()
        self.s.headers.update(HEADERS)
        try:  # collect cookies
            self.s.get(NSE_HOME, timeout=30)
            self.s.get(NSE_AR_PAGE, timeout=30)
        except Exception as e:
            print(f"  ! cookie warm-up failed: {e}")
        time.sleep(self.delay)

    def get(self, url, params=None, retries=3, **kw):
        last = None
        for attempt in range(1, retries + 1):
            try:
                r = self.s.get(url, params=params, timeout=90, **kw)
                if r.status_code in (401, 403):
                    # cookies expired or blocked: refresh the session
                    time.sleep(2 * attempt)
                    self._new_session()
                    last = f"HTTP {r.status_code}"
                    continue
                if r.status_code == 200:
                    time.sleep(self.delay)
                    return r
                last = f"HTTP {r.status_code}"
            except Exception as e:  # network error / timeout
                last = str(e)
            time.sleep(2 * attempt)
        raise RuntimeError(last or "unknown error")


# --------------------------------------------------------------------------- #
# NSE annual report listing
# --------------------------------------------------------------------------- #
def list_reports(nse: Nse, symbol: str):
    """Return list of dicts: {fy:int, url:str, submitted:str} for a symbol."""
    r = nse.get(NSE_AR_API, params={"index": "equities", "symbol": symbol})
    try:
        payload = r.json()
    except Exception:
        raise RuntimeError("non-JSON response (likely blocked)")
    rows = payload.get("data", payload) if isinstance(payload, dict) else payload
    out = []
    for row in rows or []:
        url = row.get("fileName") or row.get("attachment") or ""
        to_yr = str(row.get("toYr", "")).strip()
        if not url or not to_yr.isdigit():
            continue
        out.append(
            {"fy": int(to_yr), "url": url.strip(),
             "submitted": str(row.get("submissionDate", ""))}
        )
    return out


# --------------------------------------------------------------------------- #
# Download + validate
# --------------------------------------------------------------------------- #
def extract_pdf(content: bytes) -> bytes | None:
    """Return PDF bytes from a raw PDF or a ZIP containing PDFs (largest wins)."""
    if content[:4] == b"%PDF":
        return content
    if content[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                pdfs = [i for i in z.infolist() if i.filename.lower().endswith(".pdf")]
                if not pdfs:
                    return None
                biggest = max(pdfs, key=lambda i: i.file_size)
                data = z.read(biggest)
                return data if data[:4] == b"%PDF" else None
        except zipfile.BadZipFile:
            return None
    return None


def safe_name(s: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", s)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default="company_universe.csv")
    ap.add_argument("--out", default="real_filings")
    ap.add_argument("--years", nargs="+", type=int, default=[2022, 2023, 2024, 2025, 2026],
                    help="Financial years, e.g. 2025 means FY2025 (Apr 2024 - Mar 2025)")
    ap.add_argument("--sector", choices=["Realty", "Auto", "Capital Goods"])
    ap.add_argument("--symbols", nargs="+")
    ap.add_argument("--limit", type=int, help="only first N companies (for testing)")
    ap.add_argument("--delay", type=float, default=1.5, help="seconds between requests")
    args = ap.parse_args()

    df = pd.read_csv(args.csv)
    if args.sector:
        df = df[df["sector"] == args.sector]
    if args.symbols:
        df = df[df["nse_symbol"].isin(args.symbols)]
    if args.limit:
        df = df.head(args.limit)
    if df.empty:
        sys.exit("No companies selected.")

    out_root = Path(args.out)
    out_root.mkdir(exist_ok=True)
    log_path = out_root / "download_log.csv"
    miss_path = Path("missing_filings.csv")
    log_new = not log_path.exists()
    log_f = open(log_path, "a", newline="", encoding="utf-8")
    log = csv.writer(log_f)
    if log_new:
        log.writerow(["fetched_at_utc", "sector", "symbol", "fy", "status", "source_url", "sha256", "path"])
    miss_f = open(miss_path, "w", newline="", encoding="utf-8")
    miss = csv.writer(miss_f)
    miss.writerow(["sector", "company_name", "nse_symbol", "isin", "fy", "reason"])

    print(f"HTTP client: {CLIENT}. Companies: {len(df)}. Years: {args.years}")
    nse = Nse(args.delay)

    for i, row in enumerate(df.itertuples(index=False), 1):
        sector, name, sym, isin = row.sector, row.company_name, row.nse_symbol, row.isin
        folder = out_root / sector / safe_name(sym)
        wanted = [y for y in args.years if not (folder / f"FY{y}.pdf").exists()]
        print(f"[{i}/{len(df)}] {sector} / {sym}: need {wanted or 'nothing (all present)'}")
        if not wanted:
            continue

        try:
            reports = list_reports(nse, sym)
        except Exception as e:
            print(f"   ! listing failed: {e}")
            for y in wanted:
                miss.writerow([sector, name, sym, isin, f"FY{y}", f"listing failed: {e}"])
            continue

        by_fy = {}
        for rep in reports:
            by_fy.setdefault(rep["fy"], []).append(rep)

        for y in wanted:
            cands = by_fy.get(y, [])
            if not cands:
                miss.writerow([sector, name, sym, isin, f"FY{y}", "not listed on NSE"])
                print(f"   - FY{y}: not listed")
                continue
            saved = False
            for c in cands:  # try every candidate until one gives a valid PDF
                try:
                    content = nse.get(c["url"]).content
                except Exception as e:
                    log.writerow([datetime.now(timezone.utc).isoformat(), sector, sym, f"FY{y}",
                                  f"download_error: {e}", c["url"], "", ""])
                    continue
                pdf = extract_pdf(content)
                if pdf is None:
                    log.writerow([datetime.now(timezone.utc).isoformat(), sector, sym, f"FY{y}",
                                  "not_a_pdf", c["url"], "", ""])
                    continue
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"FY{y}.pdf"
                path.write_bytes(pdf)
                log.writerow([datetime.now(timezone.utc).isoformat(), sector, sym, f"FY{y}", "ok",
                              c["url"], hashlib.sha256(pdf).hexdigest(), str(path)])
                print(f"   + FY{y}: saved ({len(pdf)/1e6:.1f} MB)")
                saved = True
                break
            if not saved:
                miss.writerow([sector, name, sym, isin, f"FY{y}", "listed but download failed/not a PDF"])
                print(f"   ! FY{y}: listed but could not download")
            log_f.flush()
            miss_f.flush()

    log_f.close()
    miss_f.close()
    print(f"\nDone. Log: {log_path}  Missing list: {miss_path}")


if __name__ == "__main__":
    main()
