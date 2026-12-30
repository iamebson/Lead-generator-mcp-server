# Lead Generator — Handoff / Project State

**Updated 2026-12-30: Added Explee-style pipeline (LinkedIn scraping, ICP fit evaluation, outreach generation, proposal generation, opportunity scanner agent) + web API endpoints + MCP tools.**

A Google Maps business lead generator (Python + Playwright) exposed two ways:
a **CLI/MCP** path (original repo) and a **web UI** (added here).
This file documents what came from GitHub, what was changed/added, and what was
left alone, so another AI can pick this up quickly.

Repo: `https://github.com/4darsh-Dev/Lead-generator-mcp-server` (branch `main`)
Local root: `C:\Users\ogunr\Documents\Default Workspace\Lead-generator-mcp-server`

> **Maintenance rule:** This file is the source of truth for handoff. Whenever code,
> config, behavior, run instructions, or limitations change, update this document in
> the same change (new section entry or edit the relevant one). Keep it accurate —
> an outdated HANDOFF.md is worse than none.

---

## 1. What we got from GitHub (original repo)

- **Purpose**: Scrape business listings from Google Maps (name, category, address,
  phone, website, rating, reviews), validate + score each lead (0–100), export CSV.
- **Stack**: Python 3.8+, Playwright (Chromium), pandas, phonenumbers, tqdm,
  and the `mcp` package for an MCP server.
- **Original structure**:
  - `src/cli.py` — CLI entry (argparse).
  - `src/core/scraper.py` — `GoogleMapsScraper` orchestrator (`scrape()`, `scrape_and_export()`).
  - `src/services/` — browser, extraction, validation, scoring, export, state services.
  - `src/utils/` — constants (selectors/UA/config), logger (stderr for MCP STDIO), helpers.
  - `src/startup_india/` — separate "Startup India" scraping workflow (unused by the web UI).
  - `mcp_server/` — FastMCP server (`server.py`) exposing tool `scrape_google_maps`
    (STDIO transport only).
  - `main.py` — runs the CLI.
  - `check_state_logic.py`, tests in `src/tests/`.
- **Original `requirements.txt`**: heavily pinned old versions (greenlet 3.2.0, numpy
  2.2.4, pandas 2.2.3, mcp 1.6.0, etc.) that have **no wheels for Python 3.15**.
- **Original README claims** `src/scraper.py`, `src/mcp-server.py`, and an MCP server
  on `http://localhost:8080` — **these are wrong**; the real files are `src/core/scraper.py`
  and `mcp_server/server.py`, and the MCP transport is STDIO (no HTTP).

### Environment reality (important for handoff)
- Python here is **3.15.2** (very new). The original pinned `requirements.txt` will
  fail to install (source builds / missing wheels). Use `requirements_relaxed.txt`
  (package names, unpinned) instead.
- Playwright Chromium is installed globally under `%LOCALAPPDATA%\ms-playwright`.
- The venv is at `myenv\` (created via `python -m venv myenv`). Activate with
  `myenv\Scripts\python.exe` directly (PowerShell execution policy blocks
  `activate` scripts by default).

---

## 2. What we changed (fixes)

### `src/services/browser_service.py` (rewritten)
- **Stealth**: launch args (`--disable-blink-features=AutomationControlled`, etc.),
  `navigator.webdriver`/`plugins`/`languages` overrides via `add_init_script`,
  realistic locale/timezone/geolocation (NYC default), persistent browser context.
- **Cookie consent**: new `_handle_cookie_consent()` clicks the Google Maps
  "Accept all" (or "Reject all"/"Decline") dialog before searching. Verified working.
- **Stable navigation**: waits on `div[role="feed"]` instead of brittle link selectors.
- Geolocation permission + en-US locale set at context creation.
- Note: **headless is still blocked by Google Maps bot detection** (results feed never
  appears even with stealth). Use **visible mode** for reliable results.

### `src/utils/constants.py` (edited)
- Base URL changed `google.co.in` → `google.com`.
- Selectors swapped from brittle generated classes (`a.hfpxzc`, `h1.DUwDvf`) to
  stable patterns: `a[href*="/maps/place/"]`, `div[role="feed"]`, `aria-label*="stars"`,
  `data-item-id="address"/"authority"`, etc.
- Added `rating` broader selector; kept other selectors.

### `src/core/scraper.py` (small bugfix)
- Fixed callback signature: `collect_business` now accepts `(business_data, index=None)`.
  Before, the extractor passed 2 args → every business rejected → `scrape()` returned [].
  (This was why the web UI showed 0 results even in visible mode.)

### `src/services/validation_service.py` (fixed for Nigeria)
- `validate_phone_number` now:
  - Parses international (`+`) numbers region-free.
  - For local numbers, tries `default_country_code` **then falls back to `NG`**.
  - Fixes Lagos numbers (e.g. `0912 598 4938` → `+234 912 598 4938`, valid=True).
- Website validation logic unchanged (HEAD→GET→no-SSL fallback).

### `web/app.py` (created — web backend, FastAPI)
- Runs scrapes in background threads; in-memory job store `JOBS`.
- **Persistence**: appends every job to `web/logs/jobs.jsonl` (pending + completed).
- `GET /api/jobs` merges in-memory + log and **dedupes by job id (keeps last)** so a
  job isn't shown twice (was: a "pending 0" + "completed N" duplicate after restart).
- `GET /api/scrape/{id}` falls back to the log and **rebuilds results from the job's
  CSV** (for jobs that existed before a restart), converting booleans/numbers properly.
- `POST /api/scrape` accepts `query`, `max_results` (default 10), `headless` (default
  False/visible), `slow_mo`. `GET /api/download/{id}` serves the CSV.
- Runs via uvicorn on `127.0.0.1` with a dynamically allocated port (default 8000, falls back to next free port).

### `web/static/index.html` (created — single-page UI, redesigned)
- Modern dark UI: header + status pill, sticky controls, stats bar (total/avg score/
  phone-valid/with-website), filterable results table (score bar, valid/invalid badges),
  job history with per-job **👁 View** and **⬇ Download CSV** buttons, active-job
  highlight, loading/empty/error states, responsive layout.

### `web/run.py` (created — entry point)
Finds a free TCP port dynamically (preferred 8000, scans upward if taken) and runs uvicorn on it. The chosen port is written to `web/.server_port` and printed at startup.

### `start_web.bat` (created — one-click launcher)
- Creates `myenv` **only if missing**; installs deps **only once** (marker
  `myenv\.launcher_ready`); then starts the server and opens the browser.
- Repeat launches skip setup and just start the server.

### `requirements_relaxed.txt` (created)
Unpinned list of the packages from `requirements.txt`, for Python 3.15 installs.

---

## 3. What we ADDED vs the original
- Entire `web/` app (FastAPI backend + HTML/JS frontend + jobs/log storage).
- `start_web.bat` one-click launcher.
- `requirements_relaxed.txt`.
- **Explee-style pipeline** (new files, §3b):
  - `src/core/linkedin_scraper.py` — LinkedIn company/people scraper (Playwright + stealth).
  - `src/services/fit_evaluation_service.py` — ICP-based lead qualification (fit score 0–100, verdict pursue/monitor/skip).
  - `src/services/outreach_service.py` — Personalized partnership outreach message generation (email/LinkedIn/phone).
  - `src/services/proposal_service.py` — Partnership proposal .docx generation (python-docx).
  - `src/core/opportunity_scanner.py` — Orchestrator agent: scrape → evaluate → outreach → propose → export.
  - `mcp_server/tools/scraping.py` — Extended with 6 new MCP tools: scrape_linkedin_companies, evaluate_lead_fit, generate_outreach, generate_proposals, run_opportunity_scanner.
  - `web/app.py` — Extended with /api/fit/evaluate, /api/outreach/generate, /api/proposals/generate, /api/pipeline/run, /api/pipeline/{id}, /api/download/proposal/{file}.
- (All changes to original files are fixes listed in §2, not rewrites of behavior.)

## 4. What was NOT used / left as-is
- `src/startup_india/` — separate Startup India workflow; not wired into the web UI.
  Leave alone unless needed.
- `src/tests/*` — original tests; not run in this workflow.
- `check_state_logic.py` — utility script; untouched.
- The MCP server (`mcp_server/`) still exists and works via STDIO, but **the web UI
  is the intended interface now**. The MCP server has no persistent logs (logs to
  stderr only) — if MCP matters, add file logging there separately.
- `requirements.txt` (original pinned) — still present but **do not use** on Python 3.15;
  use `requirements_relaxed.txt`.

---

## 5. How to run

### Web UI (recommended)
Double-click **`start_web.bat`** (creates venv/deps once, then just runs).
Or manually:
```
cd Lead-generator-mcp-server
myenv\Scripts\python.exe web/run.py
```
Open the URL shown in the console (default http://127.0.0.1:8000, but the port
is chosen dynamically if that port is taken — the actual port is written to
`web/.server_port` and printed at startup). Use **visible** mode (headless
checkbox unchecked) — headless is blocked by Google Maps.

The web UI now has **6 tabs** covering the full pipeline:

| Tab | Purpose |
|-----|---------|
| 🔍 Leads | Google Maps scraping (existing) — view, filter, download CSV |
| 🤖 Pipeline Agent | Run the full scrape → evaluate → outreach → propose pipeline |
| 📊 Fit Evaluation | ICP fit scores, verdicts, outreach angles for all leads |
| ✉️ Outreach | Personalized messages with copy-to-button |
| 📄 Proposals | Generated `.docx` partnership proposals with download |
| 📋 Job History | All scrape + pipeline jobs with status |

Pipeline endpoints:
- `POST /api/pipeline/run` — Full pipeline: scrape → evaluate → outreach → propose
- `GET /api/pipeline/{id}` — Pipeline job status + detail view
- `GET /api/download/proposal/{file}` — Download a generated `.docx` proposal
- `POST /api/fit/evaluate`, `POST /api/outreach/generate`, `POST /api/proposals/generate` — Standalone steps

### CLI (original)
```
myenv\Scripts\python.exe src/cli.py --query "coffee shops in Seattle" --max-results 20
```
(Headed by default via the flag; see `src/cli.py --help`.)

### MCP (STDIO)
```
myenv\Scripts\python.exe mcp_server/server.py
```
Exposes `scrape_google_maps`, `scrape_linkedin_companies`, `evaluate_lead_fit`,
`generate_outreach`, `generate_proposals`, `run_opportunity_scanner`. STDIO only.

### Direct Python (pipeline agent)
```python
myenv\Scripts\python.exe -c "
from src.core.opportunity_scanner import OpportunityScanner, PipelineConfig, ICPProfile
scanner = OpportunityScanner(PipelineConfig(
    google_maps_query='restaurants in Lagos',
    linkedin_query='CEO restaurant Lagos',
    sender_name='Your Name',
    sender_company='Your Agency',
    service_offering='Digital presence & website development',
))
result = scanner.run_pipeline(headless=False)
print(result.summary)
"
```

---

## 6. Current verified behavior
- Lagos scrape: 10 restaurants, **10/10 phone-valid**, formatted `+234 …`.
- Prior runs: dentists (5), coffee shops (4), plumbers (3) all captured to CSV.
- Jobs persist to `web/logs/jobs.jsonl`; CSVs in `web/jobs/`.
- Max-results default lowered to 10 for speed (cap 500).

## 7. Known limitations / gotchas (handoff notes)
- **Google Maps bot detection**: headless returns empty shell. Use visible mode.
  For reliable headless/scale, consider an LLM browser agent (browser-use/Stagehand)
  with a persistent logged-in profile + residential proxy — bigger upgrade.
- Selectors can still drift if Google redesigns; they're role/aria-based now (more
  stable than before).
- `rating` may be "N/A" for some listings (Google layout varies).
- Scraping Google Maps / LinkedIn is ToS-restricted; keep volume low and educational.
  LinkedIn specifically has active legal/enforcement risk — prefer official APIs.
- **Pipeline proposals use placeholder contact info** (email/phone in proposal_service.py)
  — update these with real details before sending to leads.
- `proposal_service.py` requires `python-docx` and `lxml` (installed via
  `requirements_relaxed.txt`).
- Python 3.15: always install via `requirements_relaxed.txt`, not `requirements.txt`.
- PowerShell: don't rely on `activate`; call `myenv\Scripts\python.exe` directly.

## 8. Files to know (handoff map)
- Entry points: `web/run.py` (UI), `src/cli.py` (CLI), `mcp_server/server.py` (MCP).
- Core logic: `src/core/scraper.py` → services in `src/services/`.
- **Pipeline logic**: `src/core/opportunity_scanner.py` (orchestrator),
  `src/core/linkedin_scraper.py` (LinkedIn), `src/services/fit_evaluation_service.py`,
  `src/services/outreach_service.py`, `src/services/proposal_service.py`.
- Config/selectors: `src/utils/constants.py`.
- Phone validation: `src/services/validation_service.py`.
- Web: `web/app.py`, `web/static/index.html` (6-tab comprehensive UI), `web/run.py`.
- Launcher: `start_web.bat`.
- Runtime data: `web/jobs/` (CSV), `web/logs/jobs.jsonl` (job log),
  `web/proposals/` (generated .docx), `web/pipeline/` (pipeline output).

---

## 9. Maintenance (update this file on every change)

Treat `HANDOFF.md` as living documentation. On ANY change, update it in the same
commit/edit. When a change lands, update at least:

- **§2/§3** — if a file was changed/added/removed: describe what and why (bugfix vs feature).
- **§6** — if verified behavior changed: re-run a quick scrape and update counts/results.
- **§7** — if new limitations/gotchas appeared (or old ones resolved).
- **§5** — if run commands or defaults changed (e.g. default max_results, headless default, port).
- **§8** — if files moved/added/renamed.
- Add a dated note at the top if the change is significant (e.g. "Updated 2026-12-30: fixed phone validation for NG").

Rule of thumb: if another AI reading only this file would be misled about the current
state, the doc needs a update.
