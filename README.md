# 🎯 Lead Generator - Pipeline & Partnership Agent

[![MIT License](https://img.shields.io/badge/License-MIT-green.svg)](https://choosealicense.com/licenses/mit/)
[![Python 3.15+](https://img.shields.io/badge/python-3.15+-blue.svg)](https://www.python.org/downloads/)
[![Playwright](https://img.shields.io/badge/playwright-1.51.0-brightgreen.svg)](https://playwright.dev/)
[![MCP](https://img.shields.io/badge/MCP-1.6.0-orange.svg)](https://modelcontextprotocol.io/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.46.2-green.svg)](https://fastapi.tiangolo.com/)

A full-stack **lead generation and partnership pipeline** that scrapes business leads from Google Maps and LinkedIn, evaluates each lead against your Ideal Customer Profile (ICP), generates personalized outreach messages, and creates partnership proposals - all from a single web interface.

This is an Explee-style "contract agent": it scans opportunities, evaluates your fit, and prepares proposals worth pursuing.

---

## 📋 Table of Contents

- [Features](#-features)
- [Architecture](#-architecture)
- [Installation](#-installation)
- [Usage](#-usage)
  - [Web UI (Recommended)](#web-ui-recommended)
  - [CLI (Original)](#cli-original)
  - [MCP Server](#mcp-server)
  - [Direct Python (Pipeline Agent)](#direct-python-pipeline-agent)
- [Pipeline Flow](#-pipeline-flow)
- [Configuration](#-configuration)
- [Output Format](#-output-format)
- [Lead Scoring Algorithm](#-lead-scoring-algorithm)
- [ICP Fit Evaluation](#-icp-fit-evaluation)
- [Anti-Detection & Limitations](#-anti-detection--limitations)
- [Contributing](#-contributing)
- [License](#-license)
- [Disclaimer](#-disclaimer)

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🔍 **Google Maps Scraping** | Extract business data (name, category, address, phone, website, rating, reviews) with validation and scoring |
| 🔗 **LinkedIn Scraping** | Scrape company profiles from LinkedIn search results |
| 📊 **Intelligent Lead Scoring** | Rate businesses 0–100 based on website presence, reviews, and ratings |
| 🎯 **ICP Fit Evaluation** | Evaluate leads against your Ideal Customer Profile - verdicts: pursue / monitor / skip |
| ✉️ **Outreach Generation** | Personalized partnership messages (email / LinkedIn / phone) with multiple angles |
| 📄 **Proposal Generation** | Professional partnership proposals tailored to each qualified lead, as Word `.docx` or lightweight PDF |
| 🤖 **Pipeline Agent** | Orchestrates the full flow: scrape → evaluate → outreach → propose → export |
| 🌐 **Web UI** | Workbench interface with sidebar navigation and a 4-step flow (Source → Fit → Outreach → Proposals), plus master–detail Run history |
| 🔌 **MCP Server** | Expose all tools via Model Context Protocol (STDIO transport) |
| 🎭 **Anti-Detection** | Stealth JS, user-agent rotation, human-like delays, cookie consent handling |
| 🔄 **Resume Support** | Scraping sessions persist state and can be resumed after interruption |

---

## 🏗️ Architecture

```
Lead-generator-mcp-server/
├── web/
│   ├── run.py                    # Web UI entry point (dynamic port, auto browser open)
│   ├── app.py                    # FastAPI backend + API endpoints
│   ├── static/index.html         # Workbench UI (sidebar nav + flow stepper + run history)
│   ├── jobs/                     # Scraped CSVs (runtime, gitignored)
│   ├── logs/                     # Job history log (runtime, gitignored)
│   ├── proposals/                # Generated .docx / .pdf proposals (runtime, gitignored)
│   └── pipeline/                 # Pipeline output (runtime, gitignored)
├── src/
│   ├── cli.py                    # CLI entry point (argparse)
│   ├── core/
│   │   ├── scraper.py            # GoogleMapsScraper orchestrator
│   │   ├── linkedin_scraper.py   # LinkedIn company/people scraper
│   │   └── opportunity_scanner.py# Pipeline agent orchestrator
│   ├── services/
│   │   ├── browser_service.py    # Playwright browser + stealth
│   │   ├── extraction_service_v3.py
│   │   ├── validation_service.py # Phone + website validation
│   │   ├── scoring_service.py    # Lead quality scoring 0-100
│   │   ├── fit_evaluation_service.py  # ICP fit evaluation
│   │   ├── outreach_service.py   # Outreach message generation
│   │   ├── proposal_service.py   # .docx and lightweight PDF proposal generation
│   │   ├── export_service.py     # CSV/JSON export
│   │   └── state_service.py      # Scraping session state + resume
│   ├── models/
│   │   └── business.py           # Business data model
│   ├── utils/
│   │   ├── constants.py          # Selectors, user agents, scoring config
│   │   └── helpers.py            # Text cleaning, URL normalization
│   └── startup_india/            # Separate Startup India workflow (unused by web UI)
├── mcp_server/
│   ├── server.py                 # MCP server (STDIO transport)
│   ├── config.py                 # MCP server configuration
│   ├── tools/
│   │   └── scraping.py           # MCP tools (Google Maps + LinkedIn + pipeline)
│   └── logger.py                 # MCP-safe stderr logging
├── myenv/                        # Virtual environment (gitignored)
├── requirements_relaxed.txt      # Unpinned deps for Python 3.15
├── requirements.txt              # Original pinned requirements (do not use on 3.15)
├── HANDOFF.md                    # Project state documentation (living doc)
├── start_web.bat                 # One-click Windows launcher (delegates to start.py)
├── start.py                      # One-click Python launcher (venv, deps, server, browser)
└── README.md                     # This file
```

---

## 🚀 Installation

### Prerequisites

- **Python 3.15.2** (or newer)
- **pip** (Python package manager)
- **Windows** (tested on Windows; `start_web.bat` is Windows-specific)

### Step 1: Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/Lead-generator-mcp-server.git
cd Lead-generator-mcp-server
```

### Step 2: One-Click Launch (Windows)

Double-click **`start_web.bat`** (or run `start.py` directly). This will:

1. Create the virtual environment (`myenv/`) only if missing
2. Install dependencies only on the first run
3. Start the FastAPI web server on a **dynamically allocated port** (default 8000, falls back if taken)
4. Open your browser automatically to the correct URL

The console window stays open while the server runs. Press any key or Ctrl+C to stop.

If you prefer to run manually:
```powershell
myenv\Scripts\python.exe start.py
```

### Step 2: Manual Launch

```powershell
# Navigate to the project directory
cd Lead-generator-mcp-server

# Option A: One-click launcher (creates venv, installs deps, starts server, opens browser)
myenv\Scripts\python.exe start.py

# Option B: Start the web UI directly (venv must already exist)
myenv\Scripts\python.exe web/run.py
```

Open the URL shown in the console (default `http://127.0.0.1:8000`, but the port is chosen dynamically if that port is taken).

> **Note:** PowerShell execution policy may block `activate` scripts. Call `myenv\Scripts\python.exe` directly instead of using `activate`.

### Dependencies

Install via `requirements_relaxed.txt` (unpinned, compatible with Python 3.15):

```powershell
myenv\Scripts\python.exe -m pip install -r requirements_relaxed.txt
myenv\Scripts\python.exe -m playwright install chromium
```

Additional runtime deps installed automatically: `python-docx`, `fpdf2` (PDF proposals), `lxml`.

---

## 📖 Usage

### Web UI (Recommended)

The web UI is a workbench with a left sidebar and a persistent 4-step flow bar
(**Source → Fit → Outreach → Proposals**). Each step hands its data to the next:

| View | Purpose |
|------|---------|
| **Leads** | Google Maps scraping - select leads, inspect contacts and scores, download CSV |
| **Pipeline** | Run the full scan → fit → outreach → proposal flow in one pass |
| **Fit evaluation** | ICP fit scores, verdicts, angles, reasons; edit ICP criteria and re-run |
| **Outreach** | Personalized drafts for pursue leads, with copy buttons and channel choice |
| **Proposals** | Prepared `.docx` or `.pdf` partnership proposals with download; choose the format before generating or regenerating |
| **Run history** | Master–detail list of every scrape and pipeline run; open any past run to view its full results, download outputs, or continue it into the workspace |

The **sender profile** (name, company, service offering) is edited from the
sidebar footer and reused in outreach, proposals, and pipeline runs. Workspace
progress is kept in the browser session (`sessionStorage`), so a refresh does
not lose the current flow.

**Pipeline form fields:**
- Google Maps query (e.g. `"restaurants in Lagos"`)
- LinkedIn query (e.g. `"CEO restaurant Lagos"`)
- Max results for each source
- Visible browser toggle (leave on - Google Maps blocks headless)

### CLI (Original)

```powershell
myenv\Scripts\python.exe src/cli.py --query "coffee shops in Seattle" --max-results 20
myenv\Scripts\python.exe src/cli.py --query "beauty salons in London" --max-results 100 --visible
```

> Headless mode is **blocked by Google Maps bot detection** - always use visible mode (`--visible`) for reliable results.

### MCP Server (STDIO)

```powershell
myenv\Scripts\python.exe mcp_server/server.py
```

Exposes 6 MCP tools:
- `scrape_google_maps(query, max_results)`
- `scrape_linkedin_companies(query, max_results, linkedin_email, linkedin_password)`
- `evaluate_lead_fit(leads_json, icp_json)`
- `generate_outreach(leads_json, fit_results_json, channel, sender_name, sender_company)`
- `generate_proposals(leads_json, fit_results_json, sender_name, sender_company, service_offering, output_dir)`
- `run_opportunity_scanner(...)` - full pipeline in one call

### Direct Python (Pipeline Agent)

```python
from src.core.opportunity_scanner import OpportunityScanner, PipelineConfig, ICPProfile

scanner = OpportunityScanner(PipelineConfig(
    google_maps_query="restaurants in Lagos",
    linkedin_query="CEO restaurant Lagos",
    sender_name="Your Name",
    sender_company="Your Agency",
    service_offering="Digital presence & website development for local businesses",
))
result = scanner.run_pipeline(headless=False)
print(result.summary)
```

---

## 🔄 Pipeline Flow

```
┌─────────────┐    ┌──────────────────┐    ┌─────────────────┐    ┌──────────────────┐
│   Scrape    │───>│   ICP Fit Eval   │───>│   Outreach      │───>│   Proposals      │
│ Google Maps │    │  (pursue/monitor│    │  (personalized   │    │ (docx or pdf)    │
│   LinkedIn  │    │   /skip verdict) │    │   messages)     │    │                  │
└─────────────┘    └──────────────────┘    └─────────────────┘    └──────────────────┘
       │                                                │                  │
       ▼                                                ▼                  ▼
   CSV/JSON                                      Copy to clipboard   Download file
```

1. **Scan** - Scrape leads from Google Maps and/or LinkedIn
2. **Evaluate** - Each lead scored against your ICP (industry, location, size, website gap, rating, decision-maker presence)
3. **Outreach** - Personalized messages generated for "pursue" leads (website gap, decision-maker partnership, hospitality digital, general angles)
4. **Propose** - `.docx` or `.pdf` partnership proposals created for each qualified lead
5. **Export** - CSV + JSON summary with fit scores, verdicts, and proposal paths

---

## ⚙️ Configuration

### ICP Profile (`ICPProfile`)

Customize who you want to target:

```python
icp = ICPProfile(
    target_industries=["cafe", "restaurant", "law", "accounting", "clinic"],
    target_locations=["lagos", "nigeria"],
    min_lead_score=40,
    prefer_no_website=True,       # Businesses without websites are prime targets
    min_rating=4.0,               # Minimum Google Maps rating
)
```

### Sender Info

Update `sender_name`, `sender_company`, and `service_offering` in the Pipeline Agent form or in `ProposalService`/`OutreachService` before sending to real leads.

> **Note:** Proposals currently use placeholder contact info (email/phone in `src/services/proposal_service.py`). Update these with real details before sending.

---

## 📊 Output Format

### CSV Columns

| Column | Type | Description |
|--------|------|-------------|
| `name` | string | Business name |
| `category` | string | Business category/type |
| `address` | string | Full address |
| `phone` | string | Phone number (internationally formatted) |
| `phone_valid` | boolean | Phone number validation status |
| `website` | string | Website URL |
| `website_valid` | boolean | Website accessibility status |
| `rating` | float | Google Maps rating (0-5 stars) |
| `reviews` | integer | Number of reviews |
| `lead_score` | integer | Calculated lead quality score (0-100) |
| `fit_score` | integer | ICP fit score (0-100) |
| `verdict` | string | pursue / monitor / skip |
| `outreach_angle` | string | Suggested outreach angle |
| `contact_name` | string | Decision-maker name (from LinkedIn) |
| `contact_title` | string | Decision-maker title |
| `source` | string | google_maps / linkedin |

---

## 🎯 Lead Scoring Algorithm

Businesses are scored from **0-100** based on:

| Factor | Impact | Points |
|--------|--------|--------|
| **No Website** | High-quality lead for web services | +20 |
| **Invalid Website** | Needs website help | +15 |
| **High Rating (4.5+)** | Quality-focused, has budget | +10 |
| **Low Reviews (<10)** | New business, needs marketing | +10 |
| **Many Reviews (>100)** | Established, has resources | +5 |

**Base Score:** 50 points  
**Max Score:** 100 points

Leads are automatically sorted by score (highest first).

---

## 🎯 ICP Fit Evaluation

Fit evaluation adds a second layer on top of the lead score:

| Factor | Points |
|--------|--------|
| **Industry match** (target list) | +25 |
| **Excluded industry** | -40 |
| **Location match** | +20 |
| **Company size fit** | +10 |
| **No valid website** (web services target) | +20 |
| **Has live website** | +5 |
| **High lead score (≥40)** | +15 |
| **Low lead score (<40)** | -10 |
| **Good rating (≥ min_rating)** | +10 |
| **Decision-maker found on LinkedIn** | +15 |

**Verdicts:**
- **Pursue** (≥70) - Generate outreach + proposal
- **Monitor** (40–69) - Track for later
- **Skip** (<40) - Not worth pursuing

---

## 🌐 Web API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Serve the workbench web UI |
| `/api/scrape` | POST | Google Maps scrape job |
| `/api/scrape/{id}` | GET | Scrape job status + results |
| `/api/download/{id}` | GET | Download scraped CSV |
| `/api/jobs` | GET | List all jobs (scrape + pipeline) |
| `/api/fit/evaluate` | POST | ICP fit evaluation on leads |
| `/api/outreach/generate` | POST | Generate outreach messages |
| `/api/proposals/generate` | POST | Generate proposals (`format`: `docx` default, or `pdf`) |
| `/api/pipeline/run` | POST | Full pipeline agent |
| `/api/pipeline/{id}` | GET | Pipeline job status + detail |
| `/api/download/proposal/{file}` | GET | Download a proposal (`.docx` or `.pdf`) |

---

## 🎭 Anti-Detection & Limitations

### Anti-Detection Features
1. **Stealth JS** - Hides `navigator.webdriver`, overrides plugins/languages
2. **User-Agent Rotation** - Random user agents per session
3. **Human-Like Delays** - Random 1–3 second pauses between actions
4. **Cookie Consent Handling** - Auto-accepts/rejects Google Maps dialogs
5. **Realistic Headers** - Accept-Language, Accept headers

### Important Limitations

- **Google Maps blocks headless mode** - Always use visible mode (`headless=False`) for reliable results
- **LinkedIn scraping has legal/enforcement risk** - LinkedIn actively enforces against scraping. Prefer the official LinkedIn API for production use. Keep volume low and educational.
- **Selectors can drift** - Google/LinkedIn may redesign their HTML; role/aria-based selectors are more stable but not permanent
- **Python 3.15** - Use `requirements_relaxed.txt`, not the pinned `requirements.txt` (original pins lack wheels for 3.15)
- **Proposals use placeholder contact info** - Update email/phone in `proposal_service.py` before sending to real leads
- **PDF proposals need `fpdf2`** - Listed in `requirements_relaxed.txt`; PDFs use core fonts only and are typically a few KB
- **Old saved runs keep old flags** - Rating and `website_valid` fixes apply to new scrapes; re-scrape earlier runs to refresh their scores and website tags
- **Scraping is ToS-restricted** - Keep volume low, respect rate limits, comply with GDPR/CCPA

---

## 🛠️ Troubleshooting

**Issue**: No results returned (0 leads)  
**Solution**: Use visible mode (headless checkbox unchecked). Google Maps blocks headless browsing.

**Issue**: Port already in use  
**Solution**: The server automatically finds a free port. The chosen port is printed in the console and written to `web/.server_port`.

**Issue**: `playwright._impl._errors.Error: Executable doesn't exist`  
**Solution**: Run `myenv\Scripts\python.exe -m playwright install chromium`

**Issue**: PowerShell `activate` script blocked  
**Solution**: Call `myenv\Scripts\python.exe` directly instead of using `activate`.

---

## 🤝 Contributing

Contributions are welcome! Please follow these steps:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

### Development Setup

```powershell
# Clone your fork
git clone https://github.com/YOUR_USERNAME/Lead-generator-mcp-server.git
cd Lead-generator-mcp-server

# Create virtual environment
python -m venv myenv

# Install dependencies
myenv\Scripts\python.exe -m pip install -r requirements_relaxed.txt
myenv\Scripts\python.exe -m playwright install chromium

# Run the web UI
myenv\Scripts\python.exe web/run.py
```

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

Copyright (c) 2025 ADARSH MAURYA

---

## ⚠️ Disclaimer

This tool is for **educational and research purposes only**. When using this scraper:

- ✅ Respect Google Maps / LinkedIn Terms of Service
- ✅ Implement rate limiting (don't scrape too fast)
- ✅ Use responsibly for legitimate business purposes
- ✅ Comply with GDPR, CCPA, and data protection laws
- ❌ Don't use for spam or unsolicited marketing
- ❌ Don't overload Google's or LinkedIn's servers

**The authors are not responsible for misuse of this tool.**

---

## 📞 Contact & Support

- **Original Author**: ADARSH MAURYA - [@4darsh-Dev](https://github.com/4darsh-Dev)
- **Repository**: [Lead-generator-mcp-server](https://github.com/4darsh-Dev/Lead-generator-mcp-server)

### Issues & Bugs

Found a bug? Have a feature request? [Open an issue](https://github.com/4darsh-Dev/Lead-generator-mcp-server/issues)

---

⭐ **Star this repository** if you find it helpful!

Made with ❤️ by [Adarsh Maurya](https://github.com/4darsh-Dev)
