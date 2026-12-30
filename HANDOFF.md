# Lead Generator - Handoff / Project State

**Updated 2026-12-30: Email enrichment now discovers contact links, filters template placeholders, and retries WAF/Cloudflare-blocked sites in a real Playwright browser (Crowe Dafinone email now found).**
**Updated 2026-12-31: Extraction consistency fixes (rating/review parsing, website URL extraction + validation), PDF proposal option (fpdf2), and em dashes removed from all generated copy, UI strings, and docs.**
**Updated 2026-12-31: Fixed visible-mode scrapes silently returning 0 results (Playwright temp dir EPERM → project `.tmp` fallback; scrape errors now surface instead of being swallowed; accurate zero-result UI messages).**
**Updated 2026-12-31: Redesigned the web UI as a workbench (sidebar nav, 4-step flow, SVG icon system, sender profile, master–detail Run history) and fixed historical-run viewing/persistence in the backend.**
**Updated 2026-12-30: Added Explee-style pipeline (LinkedIn scraping, ICP fit evaluation, outreach generation, proposal generation, opportunity scanner agent) + web API endpoints + MCP tools.**

A Google Maps business lead generator (Python + Playwright) exposed two ways:
a **CLI/MCP** path (original repo) and a **web UI** (added here).
This file documents what came from GitHub, what was changed/added, and what was
left alone, so another AI can pick this up quickly.

Repo: `https://github.com/4darsh-Dev/Lead-generator-mcp-server` (branch `main`)
Local root: `C:\Users\ogunr\Documents\Default Workspace\Lead-generator-mcp-server`

> **Maintenance rule:** This file is the source of truth for handoff. Whenever code,
> config, behavior, run instructions, or limitations change, update this document in
> the same change (new section entry or edit the relevant one). Keep it accurate -
> an outdated HANDOFF.md is worse than none.

---

## 1. What we got from GitHub (original repo)

- **Purpose**: Scrape business listings from Google Maps (name, category, address,
  phone, website, rating, reviews), validate + score each lead (0–100), export CSV.
- **Stack**: Python 3.8+, Playwright (Chromium), pandas, phonenumbers, tqdm,
  and the `mcp` package for an MCP server.
- **Original structure**:
  - `src/cli.py` - CLI entry (argparse).
  - `src/core/scraper.py` - `GoogleMapsScraper` orchestrator (`scrape()`, `scrape_and_export()`).
  - `src/services/` - browser, extraction, validation, scoring, export, state services.
  - `src/utils/` - constants (selectors/UA/config), logger (stderr for MCP STDIO), helpers.
  - `src/startup_india/` - separate "Startup India" scraping workflow (unused by the web UI).
  - `mcp_server/` - FastMCP server (`server.py`) exposing tool `scrape_google_maps`
    (STDIO transport only).
  - `main.py` - runs the CLI.
  - `check_state_logic.py`, tests in `src/tests/`.
- **Original `requirements.txt`**: heavily pinned old versions (greenlet 3.2.0, numpy
  2.2.4, pandas 2.2.3, mcp 1.6.0, etc.) that have **no wheels for Python 3.15**.
- **Original README claims** `src/scraper.py`, `src/mcp-server.py`, and an MCP server
  on `http://localhost:8080` - **these are wrong**; the real files are `src/core/scraper.py`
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
- **Playwright temp fix (2026-12-31)**: `start()` calls `ensure_writable_temp_dir()`
  before launching. When the process TEMP folder rejects `mkdtemp` (EPERM, e.g. server
  launched from a restricted shell), TEMP/TMP fall back to a project-local `.tmp/`
  directory (gitignored). Same call added to `LinkedInScraper.start()`. This fixes
  "BrowserType.launch: EPERM ... playwright-artifacts-XXXXXX" that made API scrapes
  silently return 0 results.

### `src/core/scraper.py` - error propagation (2026-12-31)
- `scrape()` now **re-raises** exceptions instead of swallowing them and returning `[]`.
  `web/app.py::_run_scrape` records the real error on the job (`status=failed`), and the
  UI shows it. Previously the job showed `completed / error=None / 0 results` and the UI
  guessed "headless mode" even when visible mode was used.
- UI zero-result messaging now checks `job.headless`: visible-mode empty results say the
  query returned no businesses (not a headless warning).
- `src/utils/helpers.py` gained `ensure_writable_temp_dir()`.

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
- `validate_website` (2026-12-31): strips/normalizes the URL, uses browser-like
  headers, and treats HTTP 401/403/429 as a reachable site (blocking bots is not
  "no website"). HEAD → GET → no-SSL GET fallbacks kept. Before this fix every
  scraped domain failed validation because extracted values were domain-only with
  a trailing space (e.g. `"kpmg.com "`).

### Extraction fixes (2026-12-31) - `extraction_service_v3.py`, `helpers.py`
- **Rating varied between runs / missing while reviews present**: Google Maps
  renders an empty placeholder `<span aria-label=" stars">` before the real
  rating span. `_extract_rating` used the first selector match, so it sometimes
  read the empty placeholder and returned `N/A` (rating bonus +10 lost, so the
  same business scored differently between runs). It now reads the summary
  header (`.F7nice` rating span, `span.ceNzKf`, `span.MW4etd`), skips
  non-numeric labels, and only falls back to labels that are purely `N stars`
  (avoids review-histogram rows like `"5 stars, 119 reviews"`).
- **Reviews**: now read from the header aria-label (`"168 reviews"`) first, with
  the old button selector only as a fallback. Header counts like `1,414` are
  normalized to `1414`.
- **Websites tagged as none**: `_extract_website` now prefers the real target
  URL from Google's `/url?q=...` redirect href, strips `Website:` and trailing
  whitespace, and prepends `https://` when needed. `normalize_url` also strips.
  Previously only the aria-label text (`"kpmg.com "`) was kept, which failed
  validation, so Fit treated every lead as having no valid website. Sites that
  genuinely have no website (e.g. Dasod and Co) still return `N/A`.
- **Address/phone** extraction now trims whitespace.
- `extract_rating_from_label` accepts integer ratings (`4 stars`), comma decimals
  (`4,6`), and `N.N stars` labels.

### Email enrichment hardening (2026-12-30) - `email_enrichment_service.py`, `scraper.py`
- **Why**: Crowe Dafinone (`crowe.ng`) returned no email even though its contact page
  has `info@crowe.ng`. `requests` got a Cloudflare 403 challenge and the old crawler
  only tried fixed paths, so it never saw the contact page.
- **Contact link discovery**: the plain HTTP crawl now follows same-site contact links
  found on the homepage (then standard `/contact`, `/contact-us`, `/about`, ... paths,
  then other about/team links) instead of relying only on hard-coded paths.
- **Playwright fallback**: on 401/403/429/503, a Cloudflare/WAF challenge, or a
  connection error, `EmailEnrichmentService` lazily starts a Playwright browser (same
  stealth launch args as `BrowserManager`, headless setting passed from
  `GoogleMapsScraper`), waits up to 12s for the challenge to clear, then crawls
  homepage plus discovered contact pages. One browser is reused across leads;
  `scraper.py` closes it in `finally` for both `scrape()` and `scrape_and_export()`.
- **Cleanup**: decodes Cloudflare `data-cfemail` and percent-encoded `mailto:` emails,
  and filters template/example addresses found in form hints or scripts (e.g. KPMG's
  `abz@domain.com` form-validation example) via `PLACEHOLDER_DOMAINS`.
- **Current direct results**: `http://www.crowe.ng/` returns `igho.dafinone@crowe.ng`
  (personal ranking; `info@crowe.ng` is also collected from `/contact-us`),
  `https://stransact.com/` returns `eben.joels@stransact.com` (decoded from the
  homepage; `info@stransact.com` is still on `/contact`), and `http://www.kpmg.com/ng`
  returns `None` (contact form only, no public email in the pages).

### PDF proposals (2026-12-31) - `proposal_service.py`
- `ProposalService.generate(..., format="docx"|"pdf")` and
  `generate_batch(..., format=...)`. PDF rendering uses `fpdf2` with the base-14
  fonts only (no embedded fonts): output is typically ~3.7 KB and mirrors the
  DOCX sections (intro, reasons, services, scope, timeline table, investment,
  next steps, contact, signature). `_pdf_safe` maps any remaining em/en dash,
  curly quotes and other non-latin-1 characters to ASCII-safe equivalents.
- `fpdf2` added to `requirements_relaxed.txt` (installs Pillow + fonttools as
  transitive deps). If missing, requesting PDF raises a clear install hint.
- Wired through: `POST /api/proposals/generate` (`format` field),
  `POST /api/pipeline/run` (`proposal_format`), `GET /api/download/proposal/{file}`
  (sets `application/pdf` vs docx media type), MCP `generate_proposals(format)`
  and `run_opportunity_scanner(proposal_format)`, `PipelineConfig.proposal_format`,
  and the UI format selects (Outreach footer, Proposals empty state/card,
  Pipeline form). `proposal_format` defaults to `docx` everywhere for compatibility.

### Em dash removal (2026-12-31)
- Policy: no em dash (`U+2014`) in generated outreach, fit reasons, proposals,
  PDFs, UI copy, or project docs. Replaced with colons, commas, periods, or
  hyphens as grammar requires. `esc()` output is not transformed; sources were
  edited directly. Any legacy text in already-saved runs/proposals keeps its old
  characters until regenerated.

### `web/app.py` (created - web backend, FastAPI)
- Runs scrapes in background threads; in-memory job store `JOBS`, plus persisted log `web/logs/jobs.jsonl`.
- **Persistence / historical runs**: `_load_job_logs()` + `_find_job()` (memory first, then the
  persisted log keeping the last record) back `GET /api/scrape/{id}`, `GET /api/download/{id}`
  and `GET /api/pipeline/{id}`, so past runs remain viewable/downloadable after a restart.
  `GET /api/scrape/{id}` also rebuilds results from the job CSV when the record has none.
- `GET /api/jobs` merges in-memory + log and **dedupes by job id (keeps last)** so a
  job isn't shown twice. It now returns `type` (`scrape`/`pipeline`), `google_maps_query`,
  `linkedin_query`, `proposals_count` for the history list.
- Pipeline job records now store `google_maps_query`, `linkedin_query`, and the raw
  `leads` inside `results` (needed to reopen a pipeline run in the workspace).
- **Output dirs**: relative `output_dir` values (proposals / pipeline) are resolved
  against the project root via `_resolve_output_dir()`, so paths work regardless of the
  server's working directory. `GET /api/download/proposal/{filename}` uses the basename
  and searches `web/proposals/`, `web/pipeline/proposals/`, and `pipeline_output/proposals/`.
- Runs via uvicorn on `127.0.0.1` with a dynamically allocated port (default 8000, falls back to next free port).

### `web/static/index.html` (rewritten - workbench UI)
- Design system: warm-stone background, white cards, deep pine primary, semantic
  amber/red/blue states; serif display titles + sans UI; inline SVG symbol sprite
  (17 icons, no emoji), reduced-motion support, accessible focus rings and labels.
- Shell: sticky sidebar (workbench groups + sender profile footer) and a persistent
  4-step flow bar (**Source → Fit → Outreach → Proposals**) that reflects data state
  and allows jumping between steps. Views: Leads, Pipeline, Fit evaluation, Outreach,
  Proposals, Run history.
- Flow continuity: leads selection → fit evaluation (editable ICP criteria, re-run) →
  outreach generation (email/LinkedIn/phone, copy, regenerate) → `.docx` proposals →
  history. Sender profile (localStorage) reused across outreach, proposals, pipeline.
  Workspace state persists in `sessionStorage`.
- **Run history**: master–detail layout. Selecting any scrape/pipeline run loads its full
  results (results table or pipeline summary + fit table + outreach drafts + proposals),
  with Download CSV / Download proposal and **Continue actions** ("Evaluate fit" for a
  scrape run, "Open in workspace" for a pipeline run). Running jobs auto-refresh.
- Responsive down to 390px (no horizontal overflow); tables scroll inside their wrappers.
- Verified with an automated Playwright run: 42/42 UI checks (navigation, history detail,
  fit→outreach→proposals flow, downloads, settings, reload persistence, no page/console errors)
  and a layout audit at 1400/1024/768/390px across all views.

### `web/run.py` (created - entry point)
Finds a free TCP port dynamically (preferred 8000, scans upward if taken),
opens the browser automatically, writes the chosen port to
`web/.server_port`, and runs uvicorn in the foreground.

### `start.py` (created - one-click Python launcher)
Creates the venv (if missing), installs dependencies (first time only),
installs Playwright Chromium, then starts `web/run.py`. Runs in the foreground
with `pause` on every exit path so the console window stays open and errors
are visible instead of flashing closed.

### `start_web.bat` (created - one-click Windows launcher)
Delegates to `start.py`. Runs in the foreground with `pause` on exit so the
console window stays open. Uses dynamic port allocation - never conflicts
with an already-in-use port. Repeat launches skip setup and just start the
server.

### `requirements_relaxed.txt` (created)
Unpinned list of the packages from `requirements.txt`, for Python 3.15 installs.

---

## 3. What we ADDED vs the original
- Entire `web/` app (FastAPI backend + HTML/JS frontend + jobs/log storage).
- `start_web.bat` one-click launcher.
- `requirements_relaxed.txt`.
- **Explee-style pipeline** (new files, §3b):
  - `src/core/linkedin_scraper.py` - LinkedIn company/people scraper (Playwright + stealth).
  - `src/services/fit_evaluation_service.py` - ICP-based lead qualification (fit score 0–100, verdict pursue/monitor/skip).
  - `src/services/outreach_service.py` - Personalized partnership outreach message generation (email/LinkedIn/phone).
  - `src/services/proposal_service.py` - Partnership proposal .docx and lightweight PDF generation (python-docx, fpdf2).
  - `src/core/opportunity_scanner.py` - Orchestrator agent: scrape → evaluate → outreach → propose → export.
  - `mcp_server/tools/scraping.py` - Extended with 6 new MCP tools: scrape_linkedin_companies, evaluate_lead_fit, generate_outreach, generate_proposals, run_opportunity_scanner.
  - `web/app.py` - Extended with /api/fit/evaluate, /api/outreach/generate, /api/proposals/generate, /api/pipeline/run, /api/pipeline/{id}, /api/download/proposal/{file}.
- (All changes to original files are fixes listed in §2, not rewrites of behavior.)

## 4. What was NOT used / left as-is
- `src/startup_india/` - separate Startup India workflow; not wired into the web UI.
  Leave alone unless needed.
- `src/tests/*` - original tests; not run in this workflow.
- `check_state_logic.py` - utility script; untouched.
- The MCP server (`mcp_server/`) still exists and works via STDIO, but **the web UI
  is the intended interface now**. The MCP server has no persistent logs (logs to
  stderr only) - if MCP matters, add file logging there separately.
- `requirements.txt` (original pinned) - still present but **do not use** on Python 3.15;
  use `requirements_relaxed.txt`.

---

## 5. How to run

### Web UI (recommended)
Double-click **`start_web.bat`** (delegates to `start.py`, which creates venv/deps once, then just runs).
Or manually:
```
cd Lead-generator-mcp-server
myenv\Scripts\python.exe start.py
# or directly:
myenv\Scripts\python.exe web/run.py
```
Open the URL shown in the console (default http://127.0.0.1:8000, but the port
is chosen dynamically if that port is taken - the actual port is written to
`web/.server_port` and printed at startup). Use **visible** mode (headless
checkbox unchecked) - headless is blocked by Google Maps.

The web UI is a **workbench** with a sidebar and a 4-step flow bar
(**Source → Fit → Outreach → Proposals**). Views: Leads, Pipeline,
Fit evaluation, Outreach, Proposals, Run history. History is master–detail:
selecting any past run shows its full results and continue actions. The sender
profile (name/company/service offering) is edited from the sidebar footer;
workspace progress persists in `sessionStorage`.

Pipeline endpoints:
- `POST /api/pipeline/run` - Full pipeline: scrape → evaluate → outreach → propose
- `GET /api/pipeline/{id}` - Pipeline job status + detail view
- `GET /api/download/proposal/{file}` - Download a generated `.docx` or `.pdf` proposal
- `POST /api/fit/evaluate`, `POST /api/outreach/generate`, `POST /api/proposals/generate` - Standalone steps

Proposal format is selectable (`docx` default, or `pdf`) in the Outreach footer,
Proposals view, and Pipeline form; the API takes `format` (proposals) or
`proposal_format` (pipeline), and MCP tools take `format` / `proposal_format`.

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
- Web UI (verified 2026-12-31 with Playwright): all views navigate; persisted
  scrape runs open from history after a server restart; 10-lead restaurants run →
  fit (8 pursue / 2 monitor) → 8 outreach drafts → 8 `.docx` or `.pdf` proposals (download 200);
  42/42 UI checks passed; no page/console errors; no overflow at 1400/1024/768/390px.
- Visible-mode scrape via API (server launched from restricted shell, 2026-12-31):
  "big five accounting firms in lagos", 3 leads returned in ~20s; UI scrape form with
  max=2 returned 2 rows, success progress message, CSV link, run visible in history.
  Server error log is captured at `web/logs/server.out.log` (runtime, gitignored).
- Extraction consistency (2026-12-31): two live passes over 4 places returned identical
  ratings (4.8, 4.6, 4.4, 5.0) and review counts; normalized websites
  (`https://stransact.com/`, `http://www.kpmg.com/ng`, `http://www.crowe.ng/`) all
  validated True. A fresh API scrape of 3 results returned all ratings/reviews and
  3/3 websites valid.
- PDF proposals (2026-12-31): generated PDF is ~3.7 KB (vs ~36 KB DOCX), starts with
  `%PDF-`, download returns `application/pdf`; API `format=pdf|docx`, invalid format
  rejected with 400; pipeline scanner with `proposal_format="pdf"` wrote a `.pdf`.
- UI (2026-12-31): selected PDF in the Outreach footer → 8 `.pdf` cards → download 3.8 KB;
  switched to DOCX and regenerated → `.docx`; format persisted after reload; no em
  dash in Fit, Outreach, Proposals, or served HTML; no page/console errors.
- Email enrichment (2026-12-30): scrape with `enrich_emails=True` crawls each lead's
  website (homepage + discovered contact/about pages) for public emails, with a
  Playwright fallback for Cloudflare/WAF-blocked sites. Live Google Maps run
  `big five accounting firms in lagos` (max 3): KPMG Nigeria `None` (contact form only),
  Stransact Partners `eben.joels@stransact.com` (`email_valid=True`), Crowe Dafinone
  `igho.dafinone@crowe.ng` (`email_valid=True`, previously missing because
  `crowe.ng` returned a Cloudflare 403). Emails add +5 fit-score bonus, appear in lead
  tables, and are used in outreach messages (salutation + contact line).
- Proposal format (2026-12-31): `format=docx|pdf` supported in API, MCP tools, and UI;
  PDFs are ~3.7 KB each.

## 7. Known limitations / gotchas (handoff notes)
- **Google Maps bot detection**: headless returns empty shell. Use visible mode.
  For reliable headless/scale, consider an LLM browser agent (browser-use/Stagehand)
  with a persistent logged-in profile + residential proxy - bigger upgrade.
- Selectors can still drift if Google redesigns; they're role/aria-based now (more
  stable than before).
- `rating` may legitimately be "N/A" when a listing truly has no rating; extraction now
  ignores the empty `aria-label=" stars"` placeholder that previously caused random misses.
- Scraping Google Maps / LinkedIn is ToS-restricted; keep volume low and educational.
  LinkedIn specifically has active legal/enforcement risk - prefer official APIs.
- **Pipeline proposals use placeholder contact info** (email/phone in proposal_service.py)
  - update these with real details before sending to leads.
- `proposal_service.py` requires `python-docx` and `lxml` (installed via
  `requirements_relaxed.txt`); PDF output additionally requires `fpdf2` (also listed,
  pulls in Pillow and fonttools).
- **Old saved runs keep old flags**: runs scraped before the 2026-12-31 extraction fixes
  still store `website_valid=False` and sometimes missing ratings; re-scrape to refresh.
  The same applies to old outreach/proposal files for em dashes.
- **Em dash policy**: generated outreach, fit reasons, PDFs, proposal text, UI copy and
  docs must not use `U+2014`. PDF rendering defensively maps it (and other non-latin-1
  characters) to ASCII-safe equivalents.
- Python 3.15: always install via `requirements_relaxed.txt`, not `requirements.txt`.
- PowerShell: don't rely on `activate`; call `myenv\Scripts\python.exe` directly.

## 8. Files to know (handoff map)
- Entry points: `web/run.py` (UI), `src/cli.py` (CLI), `mcp_server/server.py` (MCP).
- Core logic: `src/core/scraper.py` → services in `src/services/`.
- Email enrichment: `src/services/email_enrichment_service.py` (HTTP crawl + Playwright
  fallback for WAF/Cloudflare sites, contact-link discovery, placeholder filtering).
- **Pipeline logic**: `src/core/opportunity_scanner.py` (orchestrator),
  `src/core/linkedin_scraper.py` (LinkedIn), `src/services/fit_evaluation_service.py`,
  `src/services/outreach_service.py`, `src/services/proposal_service.py`.
- Config/selectors: `src/utils/constants.py`.
- Phone validation: `src/services/validation_service.py`.
- Web: `web/app.py`, `web/static/index.html` (workbench UI: sidebar + flow stepper + history), `web/run.py`.
- Launcher: `start_web.bat`.
- Runtime data: `web/jobs/` (CSV), `web/logs/jobs.jsonl` (job log),
  `web/proposals/` (generated .docx / .pdf), `web/pipeline/` (pipeline output).

---

## 9. Maintenance (update this file on every change)

Treat `HANDOFF.md` as living documentation. On ANY change, update it in the same
commit/edit. When a change lands, update at least:

- **§2/§3** - if a file was changed/added/removed: describe what and why (bugfix vs feature).
- **§6** - if verified behavior changed: re-run a quick scrape and update counts/results.
- **§7** - if new limitations/gotchas appeared (or old ones resolved).
- **§5** - if run commands or defaults changed (e.g. default max_results, headless default, port).
- **§8** - if files moved/added/renamed.
- Add a dated note at the top if the change is significant (e.g. "Updated 2026-12-30: fixed phone validation for NG").

Rule of thumb: if another AI reading only this file would be misled about the current
state, the doc needs a update.
