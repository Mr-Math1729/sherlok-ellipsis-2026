<div align="center">

# 🔎 Blacklitt Accounting Sherlock

### Run & Configuration Guide

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![uv](https://img.shields.io/badge/uv-supported-DE5FE9?logo=uv&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-supported-0078D4?logo=windows&logoColor=white)
![macOS](https://img.shields.io/badge/macOS-supported-000000?logo=apple&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-supported-FCC624?logo=linux&logoColor=black)
![LLM](https://img.shields.io/badge/LLM-OpenAI--compatible-412991?logo=openai&logoColor=white)

*Set up, configure, and run the calibration and real-universe pipelines on any OS.*

</div>

---

## 📑 Table of Contents

1. [🛠️ Environment Setup](#1--environment-setup)
2. [🔑 Configure API Key, Model, Base URL, and Team ID](#2--configure-api-key-model-base-url-and-team-id)
3. [📂 Where to Store Data](#3--where-to-store-data)
4. [⌨️ Terminal Commands & `--` Arguments](#4--terminal-commands----arguments)
5. [💾 Where Outputs & Caches Are Saved](#5--where-outputs--caches-are-saved)
6. [🧭 Quick Command Cheat Sheet](#6--quick-command-cheat-sheet)

---

## 1. 🛠️ Environment Setup

Run all commands from the project root (`/home/maths/Projects/ellipsis/Blacklitt Case Comp`):

```bash
uv venv
uv pip install -r sherlock/requirements.txt
```

> [!IMPORTANT]
> **System requirement:** `pdftotext` (from `poppler-utils`) should be installed for fast PDF text extraction.

Pick your operating system below. Each section covers installing `uv`, `pdftotext`, and creating the environment.

### 🧩 Choose Your Platform

| Platform | Package Manager | `uv` Workflow | Plain `pip` Workflow |
|---|---|---|---|
| 🪟 **Windows** | `winget` / `scoop` / `choco` | ✅ [Jump](#-windows) | ✅ [Jump](#-windows-without-uv) |
| 🍎 **macOS** | `brew` | ✅ [Jump](#-macos) | ✅ [Jump](#-macos-without-uv) |
| 🐧 **Linux** (with `uv`) | `apt` / `dnf` / `pacman` | ✅ [Jump](#-linux-with-uv) | n/a |
| 🐧 **Linux** (normal, no `uv`) | `apt` / `dnf` / `pacman` | n/a | ✅ [Jump](#-linux-normal-without-uv) |

---

### 🪟 Windows

<details open>
<summary><b>Windows 10 / 11 (PowerShell) with <code>uv</code></b></summary>

**1. Install `uv`:**

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Or with `winget`:

```powershell
winget install --id=astral-sh.uv -e
```

**2. Install `pdftotext` (Poppler):** choose one.

```powershell
# Scoop (recommended)
scoop install poppler

# Chocolatey
choco install poppler

# Conda
conda install -c conda-forge poppler
```

> [!TIP]
> Manual option: download Poppler for Windows, unzip it, and add its `Library\bin` (or `bin`) folder to your `PATH`. Verify with `pdftotext -v`.

**3. Create the environment and install dependencies** (from the project root):

```powershell
cd "C:\path\to\Blacklitt Case Comp"
uv venv
uv pip install -r sherlock/requirements.txt
```

**4. (Optional) Activate the venv:**

```powershell
.venv\Scripts\Activate.ps1
```

> [!NOTE]
> If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once. You do **not** need to activate when using `uv run`.

</details>

### 🪟 Windows (without uv)

<details>
<summary><b>Windows with plain <code>python</code> + <code>pip</code></b></summary>

Install Python 3.10+ from [python.org](https://www.python.org/downloads/windows/) (tick **"Add python.exe to PATH"**), then install Poppler as shown above.

```powershell
cd "C:\path\to\Blacklitt Case Comp"
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r sherlock/requirements.txt
```

**Command Prompt (`cmd.exe`) activation:**

```bat
.venv\Scripts\activate.bat
```

</details>

---

### 🍎 macOS

<details open>
<summary><b>macOS (Terminal / zsh) with <code>uv</code></b></summary>

**1. Install Homebrew** (if you don't have it):

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

**2. Install `uv` and `pdftotext`:**

```bash
brew install uv poppler
```

Alternative `uv` installer:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**3. Create the environment and install dependencies** (from the project root):

```bash
cd "/path/to/Blacklitt Case Comp"
uv venv
uv pip install -r sherlock/requirements.txt
```

**4. (Optional) Activate the venv:**

```bash
source .venv/bin/activate
```

</details>

### 🍎 macOS (without uv)

<details>
<summary><b>macOS with plain <code>python3</code> + <code>pip</code></b></summary>

```bash
brew install python poppler
cd "/path/to/Blacklitt Case Comp"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r sherlock/requirements.txt
```

</details>

---

### 🐧 Linux (with uv)

<details open>
<summary><b>Linux with <code>uv</code></b></summary>

**1. Install `uv`:**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**2. Install `pdftotext` (`poppler-utils`)** for your distro:

| Distro | Command |
|---|---|
| Debian / Ubuntu / Mint | `sudo apt update && sudo apt install -y poppler-utils` |
| Fedora / RHEL / Rocky | `sudo dnf install -y poppler-utils` |
| Arch / Manjaro | `sudo pacman -S --needed poppler` |
| openSUSE | `sudo zypper install poppler-tools` |
| Alpine | `sudo apk add poppler-utils` |

**3. Create the environment and install dependencies** (from the project root):

```bash
cd "/home/maths/Projects/ellipsis/Blacklitt Case Comp"
uv venv
uv pip install -r sherlock/requirements.txt
```

**4. (Optional) Activate the venv:**

```bash
source .venv/bin/activate
```

</details>

### 🐧 Linux (normal, without uv)

<details>
<summary><b>Linux with the standard <code>venv</code> + <code>pip</code> workflow</b></summary>

**1. Install Python, venv support, and Poppler:**

```bash
# Debian / Ubuntu / Mint
sudo apt update
sudo apt install -y python3 python3-venv python3-pip poppler-utils

# Fedora / RHEL / Rocky
sudo dnf install -y python3 python3-pip poppler-utils

# Arch / Manjaro
sudo pacman -S --needed python python-pip poppler
```

**2. Create a virtual environment and install dependencies:**

```bash
cd "/home/maths/Projects/ellipsis/Blacklitt Case Comp"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r sherlock/requirements.txt
```

**3. Verify:**

```bash
python --version
pdftotext -v
python -c "import sherlock; print('sherlock import OK')"
```

> [!NOTE]
> With the venv activated, simply drop the `uv run` prefix from every command in this guide. For example, `uv run python -m sherlock.run_calibration` becomes `python -m sherlock.run_calibration`.

</details>

---

### 🔁 `uv run` vs. Plain Python

| With `uv` | Without `uv` (venv activated) |
|---|---|
| `uv venv` | `python3 -m venv .venv` |
| `uv pip install -r sherlock/requirements.txt` | `pip install -r sherlock/requirements.txt` |
| `uv run python -m sherlock.run_calibration` | `python -m sherlock.run_calibration` |
| `uv run python -m sherlock.run_universe` | `python -m sherlock.run_universe` |

> [!TIP]
> On Windows without `uv`, use `python` (not `python3`). On macOS/Linux, use `python3` outside the venv and `python` inside it.

---

## 2. 🔑 Configure API Key, Model, Base URL, and Team ID

Copy the example file to `.env` in the project root:

```bash
cp sherlock/.env.example .env
```

<details>
<summary><b>🪟 Windows equivalents</b></summary>

```powershell
# PowerShell
Copy-Item sherlock\.env.example .env
```

```bat
:: Command Prompt
copy sherlock\.env.example .env
```

</details>

Edit `.env` with your OpenAI-compatible provider details:

```env
# --- Option A: Local LM Studio ---
OPENAI_API_KEY=lm-studio
OPENAI_BASE_URL=http://127.0.0.1:1234/v1
OPENAI_MODEL=google/gemma-4-e4b
OPENAI_MAX_TOKENS=8192

# --- Option B: OpenAI ---
# OPENAI_API_KEY=sk-...
# OPENAI_BASE_URL=https://api.openai.com/v1
# OPENAI_MODEL=gpt-4o-mini

# --- Option C: NVIDIA NIM ---
# OPENAI_API_KEY=nvapi-...
# OPENAI_BASE_URL=https://integrate.api.nvidia.com/v1
# OPENAI_MODEL=nvidia/nemotron-3-ultra-550b-a55b
# OPENAI_MAX_TOKENS=16384

# --- Option D: OpenRouter ---
# OPENAI_API_KEY=sk-or-...
# OPENAI_BASE_URL=https://openrouter.ai/api/v1
# OPENAI_MODEL=qwen/qwen-2.5-72b-instruct:free

# Your competition Team ID (written into team_id column of output CSVs)
TEAM_ID=YOUR_TEAM_ID
```

### 🧠 Provider at a Glance

| Option | Provider | Best For | Needs Internet | API Key |
|:---:|---|---|:---:|---|
| **A** | 🖥️ Local LM Studio | Free, private, offline runs | ❌ | `lm-studio` (placeholder) |
| **B** | 🟢 OpenAI | Reliable, fast, low-cost (`gpt-4o-mini`) | ✅ | `sk-...` |
| **C** | 🟩 NVIDIA NIM | Large open models, long outputs (16384 tokens) | ✅ | `nvapi-...` |
| **D** | 🔀 OpenRouter | Many models, free tiers available | ✅ | `sk-or-...` |

> [!WARNING]
> Never commit your `.env` file. It contains secrets. Make sure `.env` is listed in `.gitignore`.

---

## 3. 📂 Where to Store Data

### A. 🧪 Calibration Data (`CAL-001` to `CAL-045`)

- **Source**: Provided in `Calibration File/Blacklitt_Sherlock_Calibration_<Sector>/calibration_packs/CAL-XXX/`.
- **Destination**: Copy all 45 `CAL-001`..`CAL-045` folders into:

  ```text
  Blacklitt_Sherlock_Case_Pack/calibration_packs/
  ├── manifest.csv
  ├── README.md
  ├── CAL-001/
  │   ├── annual_reports_FY2022_to_FY2026.pdf
  │   └── external/registrations_monthly.csv   (Auto packs only)
  └── ... (through CAL-045)
  ```

### B. 📈 Real NSE Company Filings

- **Source**: Download public Annual Report PDFs from **BSE India** (`bseindia.com` → search by company/ISIN from `company_universe.csv` → *Annual Reports* tab) or **NSE India** (*Corporate Filings → Annual Reports*).
- **Destination**: Store PDFs in `real_filings/<Sector>/<NSE_SYMBOL>/` using the exact `sector` and `nse_symbol` from `company_universe.csv`:

  ```text
  real_filings/
  ├── Auto/
  │   ├── MARUTI/
  │   │   ├── FY2024.pdf
  │   │   └── FY2025.pdf
  │   └── ...
  ├── Realty/
  │   ├── DLF/
  │   │   └── FY2025.pdf
  │   └── ...
  └── Capital Goods/
      ├── LT/
      │   └── FY2025.pdf
      └── ...
  ```

<details>
<summary><b>📋 Bulk-copy calibration packs (per OS)</b></summary>

```bash
# 🐧 Linux / 🍎 macOS
cp -r "Calibration File/Blacklitt_Sherlock_Calibration_<Sector>/calibration_packs/"CAL-* \
      Blacklitt_Sherlock_Case_Pack/calibration_packs/
```

```powershell
# 🪟 Windows PowerShell
Copy-Item -Recurse "Calibration File\Blacklitt_Sherlock_Calibration_<Sector>\calibration_packs\CAL-*" `
          "Blacklitt_Sherlock_Case_Pack\calibration_packs\"
```

</details>

> [!NOTE]
> Folder and file names are case-sensitive on Linux. Use the exact `sector` and `nse_symbol` values from `company_universe.csv` (for example `Capital Goods`, `LT`, `MARUTI`).

---

## 4. ⌨️ Terminal Commands & `--` Arguments

> [!TIP]
> Commands below use `uv run`. **Not using `uv`?** Activate your venv and drop the `uv run` prefix (e.g. `python -m sherlock.run_calibration`). The arguments are identical on every OS.

### A. 🧪 Calibration Runner (`sherlock.run_calibration`)

```bash
uv run python -m sherlock.run_calibration [OPTIONS]
```

| Argument | Description | Default |
|---|---|---|
| `--packs CAL-001 CAL-002 ...` | Run only specific calibration pack IDs | All 45 packs |
| `--dry-run` | Parse PDFs & external CSVs only (no LLM calls) | Off |
| `--out <path>` | Output CSV file path | `calibration_output_filled.csv` |

**Examples:**

```bash
# Sanity check (no API calls)
uv run python -m sherlock.run_calibration --dry-run

# Test 3 packs
uv run python -m sherlock.run_calibration --packs CAL-001 CAL-002 CAL-003 --out test_cal.csv

# Full 45-pack run
uv run python -m sherlock.run_calibration --out Blacklitt_Sherlock_Case_Pack/calibration_output_template.csv
```

<details>
<summary><b>🪟 Windows path note</b></summary>

Both `/` and `\` work for `--out` in PowerShell. Quote any path containing spaces:

```powershell
uv run python -m sherlock.run_calibration --out "Blacklitt_Sherlock_Case_Pack\calibration_output_template.csv"
```

</details>

<details>
<summary><b>🐧 Without <code>uv</code> (venv activated)</b></summary>

```bash
python -m sherlock.run_calibration --dry-run
python -m sherlock.run_calibration --packs CAL-001 CAL-002 CAL-003 --out test_cal.csv
python -m sherlock.run_calibration --out Blacklitt_Sherlock_Case_Pack/calibration_output_template.csv
```

</details>

---

### B. 🏢 Real Universe Runner (`sherlock.run_universe`)

```bash
uv run python -m sherlock.run_universe [OPTIONS]
```

| Argument | Description | Default |
|---|---|---|
| `--filings-dir <dir>` | Root folder containing `<Sector>/<NSE_SYMBOL>/*.pdf` | `real_filings` |
| `--sector <name>` | Filter to one sector: `Realty`, `Auto`, or `Capital Goods` | All 3 sectors |
| `--out <path>` | Output CSV file path (max 10 findings per sector) | `findings_filled.csv` |

**Examples:**

```bash
# Run all sectors with downloaded PDFs
uv run python -m sherlock.run_universe --out Blacklitt_Sherlock_Case_Pack/findings_template.csv

# Run a single sector
uv run python -m sherlock.run_universe --sector Realty --out realty_findings.csv
```

<details>
<summary><b>🐧 Without <code>uv</code> (venv activated)</b></summary>

```bash
python -m sherlock.run_universe --out Blacklitt_Sherlock_Case_Pack/findings_template.csv
python -m sherlock.run_universe --sector Realty --out realty_findings.csv
```

</details>

> [!NOTE]
> Sector names containing spaces must be quoted: `--sector "Capital Goods"`.

---

## 5. 💾 Where Outputs & Caches Are Saved

| File / Folder | Purpose |
|---|---|
| `Blacklitt_Sherlock_Case_Pack/calibration_output_template.csv` | Final 45-row calibration submission CSV |
| `Blacklitt_Sherlock_Case_Pack/findings_template.csv` | Final ranked findings CSV (up to 10 per sector) |
| `Blacklitt_Sherlock_Case_Pack/dropped_findings.csv` | Log of dropped candidates (unit/scope artifacts & unverified citations) |
| `sherlock_cache/calibration/CAL-XXX/` | Cached FY extractions (`FY202X.json`) and `verdict.json` |
| `sherlock_cache/universe/<Sector>/<SYM>/` | Cached PDF pages (`*.pages.json`), FY extractions (`FY202X.json`), and `verdict.json` |

### ⚡ Cache Tips

#### Re-run Judge only
*(fast, skips PDF parsing & Stage 1 extraction)*

```bash
find sherlock_cache/universe -name "verdict.json" -delete
uv run python -m sherlock.run_universe --out Blacklitt_Sherlock_Case_Pack/findings_template.csv
```

<details>
<summary><b>🪟 Windows PowerShell equivalent</b></summary>

```powershell
Get-ChildItem -Path sherlock_cache\universe -Recurse -Filter verdict.json | Remove-Item -Force
uv run python -m sherlock.run_universe --out Blacklitt_Sherlock_Case_Pack\findings_template.csv
```

</details>

<details>
<summary><b>🐧 Without <code>uv</code></b></summary>

```bash
find sherlock_cache/universe -name "verdict.json" -delete
python -m sherlock.run_universe --out Blacklitt_Sherlock_Case_Pack/findings_template.csv
```

</details>

#### Full clean re-run
*(re-extracts everything from PDFs)*

```bash
rm -rf sherlock_cache/universe
```

<details>
<summary><b>🪟 Windows PowerShell equivalent</b></summary>

```powershell
Remove-Item -Recurse -Force sherlock_cache\universe
```

```bat
:: Command Prompt
rmdir /s /q sherlock_cache\universe
```

</details>

> [!CAUTION]
> A full clean re-run deletes every cached extraction and will trigger new LLM calls for every filing. On paid providers this costs tokens and time. Prefer the **Judge-only** re-run when possible.

---

## 6. 🧭 Quick Command Cheat Sheet

| Task | 🐧 Linux / 🍎 macOS | 🪟 Windows (PowerShell) |
|---|---|---|
| Create venv (`uv`) | `uv venv` | `uv venv` |
| Create venv (plain) | `python3 -m venv .venv` | `python -m venv .venv` |
| Activate venv | `source .venv/bin/activate` | `.venv\Scripts\Activate.ps1` |
| Install deps (`uv`) | `uv pip install -r sherlock/requirements.txt` | `uv pip install -r sherlock/requirements.txt` |
| Install deps (plain) | `pip install -r sherlock/requirements.txt` | `pip install -r sherlock/requirements.txt` |
| Copy env file | `cp sherlock/.env.example .env` | `Copy-Item sherlock\.env.example .env` |
| Check `pdftotext` | `pdftotext -v` | `pdftotext -v` |
| Dry run | `uv run python -m sherlock.run_calibration --dry-run` | `uv run python -m sherlock.run_calibration --dry-run` |
| Full calibration | `uv run python -m sherlock.run_calibration --out ...` | `uv run python -m sherlock.run_calibration --out ...` |
| Full universe | `uv run python -m sherlock.run_universe --out ...` | `uv run python -m sherlock.run_universe --out ...` |
| Clear verdict cache | `find sherlock_cache/universe -name verdict.json -delete` | `Get-ChildItem sherlock_cache\universe -Recurse -Filter verdict.json \| Remove-Item` |
| Wipe universe cache | `rm -rf sherlock_cache/universe` | `Remove-Item -Recurse -Force sherlock_cache\universe` |

---

<div align="center">

**🕵️ Happy sleuthing!**

*Found an issue with the setup? Check your `.env`, confirm `pdftotext -v` works, and try `--dry-run` first.*

</div>
