You will need pandas and curl_cffi

pip install requests pandas curl_cffi   # curl_cffi is optional but helps with NSE blocking
python download_filings.py --limit 3 --years 2025      # quick test
python download_filings.py --years 2025 2026 2024      # priority years first
python download_filings.py                              # everything, FY2022-FY2026
