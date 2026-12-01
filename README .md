<div align="center">

⚠️ This project has been made with heavy assistance from AI, aka vibecoded. Use at your risk. It has been tested on my machine using a local ai Gemma-4-e4b in lm-studio (llama.cpp) to parse the pdfs and give the judgement.


</div>
<div align="center">

# 🔍 Blacklitt Accounting Sherlock

### AI-assisted forensic accounting for NSE-listed companies

**Team FAAH!!!** · Ellipsis 2026 Case Challenge

![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)
![LLM](https://img.shields.io/badge/LLM-OpenAI--compatible-412991?logo=openai&logoColor=white)
![Sectors](https://img.shields.io/badge/sectors-Realty%20%7C%20Auto%20%7C%20Capital%20Goods-orange)
![Status](https://img.shields.io/badge/status-submitted-success)

*Read the annual report. Compare it to peers. Compare it to its own past. Then argue against ourselves before flagging anything.*

</div>

---

## 📖 Table of Contents

- [What is Sherlock?](#-what-is-sherlock)
- [The Two Lenses](#-the-two-lenses)
- [Pipeline Architecture](#-pipeline-architecture)
- [Stage-by-Stage Walkthrough](#-stage-by-stage-walkthrough)
- [Design Principles](#-design-principles)
- [Repository Structure](#-repository-structure)
- [Getting Started](#-getting-started)
- [Usage](#-usage)
- [Outputs](#-outputs)
- [Data Collection](#-data-collection)
- [Team](#-team)

---



## 🕵️ What is Sherlock?

Sherlock is an end-to-end pipeline that reads the annual reports of NSE-listed companies in **Realty**, **Auto** and **Capital Goods**, and surfaces accounting behaviour that deserves a closer look by an analyst.

It looks for two kinds of signals:

| Signal | Question it answers |
|---|---|
| **`peer_deviation`** | Does this company's accounting look materially different from comparable companies in its business sub-group? |
| **`practice_change`** | Has this company changed how it accounts for things compared with its own earlier filings? |

It then plays devil's advocate: every candidate is tested against the **strongest legitimate business explanation** before it is allowed into the final ranking.

**Deliverables**

- 📄 `calibration_output_template.csv` – results for the **45 fictional calibration packs**
- 📄 `findings_template.csv` – the **top 10 findings per sector** for the real universe

---

## 🔬 The Two Lenses

### 1. Peer deviation
Companies are grouped by `business_subgroup`. For each group we compute the **median and IQR** of key ratios and flag companies that sit far outside the pack, **in a direction that matters** (e.g. aggressive rather than conservative).

### 2. Practice change
Each company is compared with itself over time. We look for:
- **Comparative restatements**: prior-year numbers that quietly differ from what was originally reported
- **Auditor changes**
- Shifts in disclosed accounting policies and related-party transactions

---

## 🏗️ Pipeline Architecture

```mermaid
flowchart LR
    A[📥 NSE filings<br/>python_download] --> B[pdf_parser.py<br/>Page-tagged text]
    B --> C[extractor.py<br/>Stage 1 · READ]
    C --> D[peer_mapper.py<br/>Stage 2-3 · MAP & COMPARE]
    D --> E[judge.py<br/>Stage 4-5 · JUDGE & RANK]
    E --> F[(calibration_output_template.csv)]
    E --> G[(findings_template.csv)]
    D -.-> H[(dropped_findings.csv)]
    I[llm_client.py] --- C
    I --- E
    J[config.py / .env] --- I
```

---

## 🧩 Stage-by-Stage Walkthrough

### ⚙️ `config.py`: Configuration
Loads `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` and `TEAM_ID` from a `.env` file, so the same code runs against OpenAI or any compatible local server.

### 🤖 `llm_client.py`: Robust LLM client
An OpenAI-compatible client (official `openai` SDK with an `httpx` fallback), built to survive messy model output:
- **Local-server friendly**: automatically disables `json_mode` when the server returns HTTP 400
- Strips `<think>…</think>` reasoning tags
- **Repairs broken JSON**: trailing commas and truncated output
- Automatic **retries**

### 📑 `pdf_parser.py`: Page-aware PDF reading
- Extracts text with `pdftotext` (falls back to `pypdf`), tagging every page as `[Page N]`
- **Splits multi-year PDFs by fiscal year**
- Scores pages on financial keywords and selects the most relevant ones, up to **60k characters** per filing, so the LLM sees the important notes, not the glossy cover

### 📖 `extractor.py`: Stage 1 · READ
Turns each filing into structured per-FY JSON:

```text
statement_scope · reporting_unit · financials_inr_cr · comparatives
auditor · accounting policies · related-party transactions (RPTs)
```

- **Normalises Lakh / Million → INR Crore** so every company is on one scale
- Loads the Auto sector's external `registrations_monthly.csv` for operating-metric cross-checks

### 🗺️ `peer_mapper.py`: Stage 2–3 · MAP & COMPARE
- Groups companies by `business_subgroup`
- Computes median / IQR ratios per group
- Detects **directional `peer_deviation`** outliers and **`practice_change`** events
- Filters likely **artifacts**: 10x / 100x unit slips, >4x jumps, and standalone-vs-consolidated scope mismatches. These go to **`dropped_findings.csv`**, not the trash: nothing disappears silently.

### ⚖️ `judge.py`: Stage 4–5 · JUDGE & RANK
- Tests every candidate against the **strongest legitimate business explanation**
- Computes `profit_effect_inr_cr`, the estimated impact on profit
- Enforces a **non-accusatory tone** (we flag questions, not verdicts)
- **Verifies every quote against the source `[Page N]` text**, rejecting boilerplate and any pipeline-leaked text

### 🏃 `run_calibration.py` / `run_universe.py`: Runners
CLI entry points with **disk caching** under `sherlock_cache/`:

| Cache file | Contents |
|---|---|
| `*.pages.json` | Parsed, page-tagged text |
| `FY20XX.json` | Extracted per-year financials |
| `verdict.json` | Judge output |

Findings are ranked by **PBT-relative materiality** (effect size as a share of profit before tax), so a ₹50 Cr issue at a small firm outranks the same ₹50 Cr at a giant.

---

## 🧭 Design Principles

1. **Evidence or it didn't happen.** Every finding must cite a quote that is verified against the actual page text.
2. **Argue against yourself.** A flag must survive the best innocent explanation.
3. **Unit and scope hygiene first.** Most "anomalies" in Indian filings are really Lakh-vs-Crore or standalone-vs-consolidated mix-ups. We filter them out explicitly and log them.
4. **Materiality over noise.** Rank by impact relative to PBT, not by raw size.
5. **Neutral language.** Sherlock raises questions for analysts; it never accuses.
6. **Fast, reproducible reruns.** Aggressive caching means a change to the judge doesn't re-read 100 PDFs.
7. **Model-agnostic.** Works with hosted or local OpenAI-compatible models.

---

## 📁 Repository Structure

```text
.
├── sherlock/
│   ├── config.py            # .env loading
│   ├── llm_client.py        # resilient LLM client
│   ├── pdf_parser.py        # page-tagged PDF text +
FY splitting
│   ├── extractor.py         # Stage 1: structured extraction
│   ├── peer_mapper.py       # Stage 2-3: peer + history comparison
│   ├── judge.py             # Stage 4-5: judging + ranking
│   ├── run_calibration.py   # CLI: 45 calibration packs
│   └── run_universe.py      # CLI: full NSE universe
├── python_download/         # NSE data download script
├── sherlock_cache/          # auto-generated cache 
├── calibration_output_template.csv
├── findings_template.csv
├── dropped_findings.csv
├── .env.example
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites
- Python 3.10+
- `poppler-utils` for `pdftotext` (optional, `pypdf` is used as fallback)
- An OpenAI-compatible endpoint (OpenAI, or a local server such as LM Studio / Ollama / vLLM)

### Instructions

It is included in the file named ```INSTRUCTIONS.md```

### Configure

Create a `.env` file in the project root:

```ini
OPENAI_API_KEY=your-key-here
OPENAI_BASE_URL=https://api.openai.com/v1   # or http://localhost:1234/v1
OPENAI_MODEL=your-model-name
TEAM_ID=your-team-id
```

---

## ▶️ Usage

Also included in ```INSTRUCTIONS.md```

> 💡 Re-running is cheap. Parsed pages, extracted financials and verdicts are cached in `sherlock_cache/`. Delete a cached file to force that step to run again.

---

## 📤 Outputs

| File | Description |
|---|---|
| `calibration_output_template.csv` | Verdicts for all 45 fictional calibration packs |
| `findings_template.csv` | Top 10 ranked findings per sector, with evidence quotes, page references and `profit_effect_inr_cr` |
| `dropped_findings.csv` | Candidates filtered out as unit / scope artifacts, kept for transparency and audit |

---

## 📥 Data Collection

The `python_download/` folder contains our script for downloading company filings and data from **NSE**, giving us the raw annual reports that feed `pdf_parser.py`. The script keeps the downloaded files in `python_download/real_fillings/`. But the python needs `python_download/company_universe.csv` with valid NSE company codes to work. An example company_universe.csv has been provided.
<div>
    You will need pandas and curl_cffi.
    Run these commands in your terminal after changing directory to `./python_download`
    
```
pip install requests pandas curl_cffi
python download_filings.py --limit 3 --years 2025      # quick test
python download_filings.py --years 2025 2026 2024      # priority years first
python download_filings.py                              # everything, FY2022-FY2026
```

</div>

<div align="center">

⚠️ This script is for non-commercial use only and may flag your ip if used repeatedly.



</div>

---

## 👥 Team

<div align="center">

### **FAAH!!!**

| Member | Github url |
|:---:| :---:|
| **Mr-Math1729** | https://github.com/Mr-Math1729 |
| **Arha Bhattacharya** | https://github.com/ArhaBhattacharya/ |
| **Souriddha Mandal** | https://github.com/souriddham-prog/ |

*Built for the Ellipsis 2026 Case Challenge*
<div>
By the students of Indian Statistical Institute, Kolkata course B. Stat 1st year.
</div>
</div>

---

<div align="center">

⚠️ *Sherlock surfaces questions for human review. Findings are not allegations of wrongdoing.*


</div>

## License

This project is licensed under the GNU General Public License v3.0.

[See the full license text](./LICENSE)
