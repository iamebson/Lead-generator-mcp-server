"""
Email enrichment service.

Crawls a business website (homepage + contact/about pages) and extracts
public email addresses. Prefers personal/professional addresses
(firstname.lastname@...) over generic ones (info@, support@, ...).

Used as an optional enrichment step after scraping, so the lead pipeline
can include contact emails for outreach.
"""

import re
import time
from typing import List, Optional, Set
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from src.utils.constants import DEFAULT_VIEWPORT, HTTP_HEADERS
from src.utils.helpers import ensure_writable_temp_dir
from src.utils.logger import get_logger

logger = get_logger(__name__)


class EmailEnrichmentService:
    """
    Enriches business leads with email addresses found on their website.

    Strategy:
      1. Fetch the homepage (and /contact, /about, /team pages, plus
         contact/about links discovered on the homepage).
      2. Extract emails from visible text and mailto: links.
      3. If the site blocks plain HTTP clients (Cloudflare/WAF challenges,
         403/429/503), retry the crawl in a real Playwright browser which can
         clear the challenge and render JavaScript content.
      4. Rank results: personal names (firstname.lastname) first, then
         anything with a dot, then shortest; generic prefixes
         (info@, support@, ...) are deprioritized.
      5. Return the single best email, or None if none found.
    """

    EMAIL_REGEX = r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"

    GENERIC_LOCALS = {
        "admin", "support", "info", "contact", "hello", "sales", "marketing",
        "webmaster", "postmaster", "noreply", "no-reply", "billing", "help",
        "service", "office", "team", "careers", "jobs",
    }

    # Example / template addresses that appear in form hints or scripts.
    PLACEHOLDER_DOMAINS = {
        "example.com", "example.org", "example.net", "domain.com",
        "email.com", "test.com", "yourdomain.com", "company.com",
        "site.com", "sample.com", "sentry.io", "wixpress.com",
    }

    # Pages to try after the homepage, in order.
    EXTRA_PATHS = ("/contact", "/contact-us", "/about", "/about-us", "/team")

    # Challenge / bot-wall detection.
    BLOCKED_STATUS_CODES = {401, 403, 429, 503}
    CHALLENGE_MARKERS = (
        "just a moment",
        "attention required",
        "checking your browser",
        "verify you are human",
        "cf-chl",
        "challenge-platform",
    )

    BROWSER_UA = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
    BROWSER_LAUNCH_ARGS = [
        "--disable-blink-features=AutomationControlled",
        "--disable-features=IsolateOrigins,site-per-process",
        "--no-sandbox",
        "--disable-setuid-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-translate",
        "--disable-background-networking",
        "--disable-sync",
        "--mute-audio",
    ]
    STEALTH_JS = """
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
    Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
    window.chrome = { runtime: {} };
    """

    def __init__(
        self,
        timeout: int = 10,
        max_pages: int = 3,
        delay_seconds: float = 1.0,
        respect_robots: bool = False,
        headless: bool = True,
        browser_manager=None,
    ):
        """
        Args:
            timeout: Seconds to wait for each page request.
            max_pages: Maximum pages to crawl per website (homepage + extras).
            delay_seconds: Delay between page requests (politeness).
            respect_robots: Not implemented; kept for future use.
            headless: Run the Playwright fallback browser headless.
            browser_manager: Optional already-running BrowserManager whose
                browser context should be reused for the Playwright fallback
                (Playwright's sync API cannot be started twice in one thread).
        """
        self.timeout = timeout
        self.max_pages = max(1, max_pages)
        self.delay_seconds = delay_seconds
        self.headless = headless
        self.browser_manager = browser_manager
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Connection": "keep-alive",
            }
        )
        self._playwright = None
        self._browser = None

    def close(self) -> None:
        """Close the lazy fallback browser, if one was started."""
        try:
            if self._browser is not None:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._playwright is not None:
                self._playwright.stop()
        except Exception:
            pass
        self._browser = None
        self._playwright = None

    def enrich(self, website: str) -> Optional[str]:
        """
        Find the best email address for a business website.

        Args:
            website: Website URL (may or may not include scheme).

        Returns:
            Best email address string, or None if none found.
        """
        if not website or website == "N/A":
            return None

        url = website.strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        parsed = urlparse(url)
        if not parsed.netloc:
            return None
        base = f"{parsed.scheme}://{parsed.netloc}"

        all_emails: Set[str] = set()
        fallback_to_browser = False
        homepage_final = url
        homepage_html: Optional[str] = None

        # Fetch the homepage first with plain HTTP.
        try:
            resp = self.session.get(url, timeout=self.timeout, verify=False)
            if self._is_challenge_response(resp):
                fallback_to_browser = True
            elif resp.status_code == 200:
                homepage_html = resp.text or ""
                homepage_final = resp.url or url
                all_emails.update(self._extract_emails(homepage_html, homepage_final))
            elif resp.status_code in self.BLOCKED_STATUS_CODES:
                fallback_to_browser = True
        except Exception as exc:  # noqa: BLE001
            logger.debug("Email enrichment homepage failed for %s: %s", url, exc)
            fallback_to_browser = True

        # Crawl discovered contact/about links plus the standard extra paths.
        if homepage_html is not None:
            parsed_final = urlparse(homepage_final)
            final_base = (
                f"{parsed_final.scheme}://{parsed_final.netloc}"
                if parsed_final.netloc
                else base
            )
            discovered_primary = self._discover_contact_urls(
                homepage_html, homepage_final, only_contact=True
            )
            discovered_all = self._discover_contact_urls(
                homepage_html, homepage_final
            )
            candidates = (
                discovered_primary
                + [final_base + path for path in self.EXTRA_PATHS]
                + discovered_all
            )
            candidates = self._dedupe_urls(candidates, {homepage_final, url})
            for url_to_fetch in candidates[: max(0, self.max_pages - 1)]:
                try:
                    resp = self.session.get(
                        url_to_fetch, timeout=self.timeout, verify=False
                    )
                    if self._is_challenge_response(resp):
                        fallback_to_browser = True
                        continue
                    if resp.status_code == 200:
                        html = resp.text or ""
                        final_url = resp.url or url_to_fetch
                        emails = self._extract_emails(html, final_url)
                        all_emails.update(emails)
                        logger.debug(
                            "Email enrichment %s: %d emails found",
                            url_to_fetch,
                            len(emails),
                        )
                except Exception as exc:  # noqa: BLE001
                    logger.debug(
                        "Email enrichment failed for %s: %s", url_to_fetch, exc
                    )
                    continue

                if self.delay_seconds > 0:
                    time.sleep(self.delay_seconds)

        # Retry blocked / JS-heavy / WAF-protected sites in a real browser.
        if fallback_to_browser and not all_emails:
            try:
                browser_emails = self._enrich_with_browser(url, self.max_pages)
                all_emails.update(browser_emails)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Browser email enrichment failed for %s: %s", url, exc)

        return self._pick_best(all_emails)

    # -- internal helpers -------------------------------------------------

    def _is_challenge_response(self, response: requests.Response) -> bool:
        """Return True when the response is a bot wall / challenge page."""
        if response.status_code in self.BLOCKED_STATUS_CODES:
            return True
        headers = getattr(response, "headers", {}) or {}
        if str(headers.get("cf-mitigated", "")).lower() == "challenge":
            return True
        try:
            snippet = (response.text or "")[:8000].lower()
        except Exception:
            return False
        return any(marker in snippet for marker in self.CHALLENGE_MARKERS)

    @staticmethod
    def _dedupe_urls(urls: List[str], exclude: Set[str]) -> List[str]:
        """Deduplicate URLs and drop fragments / already visited pages."""
        seen = {EmailEnrichmentService._url_key(u) for u in exclude}
        result: List[str] = []
        for url in urls:
            key = EmailEnrichmentService._url_key(url)
            if not key or key in seen:
                continue
            seen.add(key)
            result.append(url)
        return result

    @staticmethod
    def _url_key(url: str) -> str:
        return (url or "").split("#")[0].strip().rstrip("/").lower()

    @staticmethod
    def _discover_contact_urls(
        html: str, base_url: str, only_contact: bool = False
    ) -> List[str]:
        """Find same-site contact/about/team links, best candidates first."""
        try:
            soup = BeautifulSoup(html, "html.parser")
        except Exception:  # noqa: BLE001
            return []

        parsed_base = urlparse(base_url)
        base_domain = parsed_base.netloc.lower().lstrip("www.")
        scored = []
        seen: Set[str] = set()

        for anchor in soup.find_all("a", href=True):
            href = (anchor.get("href") or "").strip()
            if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            full = urljoin(base_url, href)
            parsed = urlparse(full)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                continue
            domain = parsed.netloc.lower().lstrip("www.")
            if (
                domain != base_domain
                and not domain.endswith("." + base_domain)
                and not base_domain.endswith("." + domain)
            ):
                continue
            full_no_fragment = full.split("#")[0]
            if EmailEnrichmentService._url_key(full_no_fragment) == EmailEnrichmentService._url_key(base_url):
                continue
            text = (anchor.get_text(" ", strip=True) or "").lower()
            haystack = f"{parsed.path} {text}".lower()
            if "contact" in haystack:
                score = 0
            elif not only_contact and any(
                word in haystack
                for word in ("about", "team", "people", "leadership")
            ):
                score = 1
            else:
                continue
            key = EmailEnrichmentService._url_key(full_no_fragment)
            if key in seen:
                continue
            seen.add(key)
            scored.append((score, len(parsed.path), full_no_fragment))

        scored.sort(key=lambda item: (item[0], item[1], item[2]))
        return [item[2] for item in scored]

    @staticmethod
    def _extract_emails(html: str, base_url: str) -> Set[str]:
        """Extract email addresses from HTML text and mailto: links."""
        emails: Set[str] = set()

        # From visible text.
        for match in re.finditer(EmailEnrichmentService.EMAIL_REGEX, html):
            emails.add(match.group(0).lower())

        # Cloudflare-obfuscated emails (data-cfemail hex encoding).
        for encoded in re.findall(
            r'data-cfemail=["\']([0-9a-fA-F]+)["\']', html
        ):
            try:
                key = int(encoded[:2], 16)
                decoded = "".join(
                    chr(int(encoded[i : i + 2], 16) ^ key)
                    for i in range(2, len(encoded), 2)
                )
                if re.fullmatch(EmailEnrichmentService.EMAIL_REGEX, decoded):
                    emails.add(decoded.lower())
            except Exception:  # noqa: BLE001
                pass

        # From mailto: links.
        try:
            soup = BeautifulSoup(html, "html.parser")
            for anchor in soup.find_all("a", href=True):
                href = anchor["href"].strip()
                if href.lower().startswith("mailto:"):
                    email = unquote(href[len("mailto:"):].split("?")[0]).strip().lower()
                    if re.fullmatch(EmailEnrichmentService.EMAIL_REGEX, email):
                        emails.add(email)
        except Exception:  # noqa: BLE001
            pass

        return {
            email
            for email in emails
            if not EmailEnrichmentService._is_placeholder_email(email)
        }

    @staticmethod
    def _is_placeholder_email(email: str) -> bool:
        """Filter out template/example addresses found in scripts or form hints."""
        domain = email.rsplit("@", 1)[-1].lower().strip(".")
        if domain in EmailEnrichmentService.PLACEHOLDER_DOMAINS:
            return True
        return domain.endswith((".example", ".invalid", ".localhost"))

    def _ensure_browser(self) -> None:
        """Start the shared fallback Playwright browser on demand."""
        if self._browser is not None:
            return
        ensure_writable_temp_dir()
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(
            headless=self.headless,
            args=self.BROWSER_LAUNCH_ARGS,
        )
        logger.debug(
            "Email enrichment browser started (headless=%s)", self.headless
        )

    @staticmethod
    def _page_is_challenge(page) -> bool:
        """Return True while the page still shows a bot challenge."""
        try:
            title = (page.title() or "").lower()
            if any(
                marker in title
                for marker in ("just a moment", "attention required", "checking your browser")
            ):
                return True
            content = (page.content() or "")[:10000].lower()
            return any(
                marker in content
                for marker in ("cf-chl", "challenge-platform", "verify you are human")
            )
        except Exception:  # noqa: BLE001
            return False

    def _wait_for_challenge(self, page, max_wait_seconds: float = 12.0) -> None:
        """Wait for a Cloudflare-style challenge to clear, if present."""
        deadline = time.time() + max_wait_seconds
        while time.time() < deadline:
            if not self._page_is_challenge(page):
                return
            try:
                page.wait_for_timeout(1000)
            except Exception:  # noqa: BLE001
                time.sleep(1.0)

    def _browser_load(self, page, url: str) -> dict:
        """Load a URL in Playwright, clear challenges, return emails/html."""
        try:
            response = page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=max(self.timeout, 10) * 1000,
            )
            status = response.status if response else None
        except Exception as exc:  # noqa: BLE001
            logger.debug("Browser navigation failed for %s: %s", url, exc)
            return {"emails": set(), "final_url": url, "html": "", "base": ""}

        self._wait_for_challenge(page)
        try:
            page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass
        try:
            html = page.content()
            final_url = page.url or url
        except Exception:  # noqa: BLE001
            html = ""
            final_url = url

        parsed = urlparse(final_url)
        base = f"{parsed.scheme}://{parsed.netloc}" if parsed.netloc else ""
        emails = self._extract_emails(html, final_url)
        logger.debug(
            "Browser email enrichment %s -> status=%s, %d emails",
            final_url,
            status,
            len(emails),
        )
        return {
            "emails": emails,
            "final_url": final_url,
            "html": html,
            "base": base,
        }

    def _enrich_with_browser(self, url: str, max_pages: int) -> Set[str]:
        """Crawl a website in a real Playwright browser and extract emails."""
        context = None
        page = None
        owns_context = False

        # Reuse the scraper's running browser when available: Playwright's sync
        # API cannot be started a second time in the same thread. Create a
        # fresh context in that browser so cookies/UA stay isolated from
        # Google Maps.
        manager = self.browser_manager
        manager_browser = getattr(manager, "browser", None)
        if manager is not None and manager_browser is not None:
            try:
                context = manager_browser.new_context(
                    user_agent=self.BROWSER_UA,
                    viewport=DEFAULT_VIEWPORT,
                    locale="en-US",
                    timezone_id="America/New_York",
                )
                context.add_init_script(self.STEALTH_JS)
                page = context.new_page()
                page.set_extra_http_headers(HTTP_HEADERS)
                owns_context = True
            except Exception as exc:  # noqa: BLE001
                logger.debug("Could not create email context in scraper browser: %s", exc)
                context = None
                page = None

        if page is None:
            self._ensure_browser()
            context = self._browser.new_context(
                user_agent=self.BROWSER_UA,
                viewport=DEFAULT_VIEWPORT,
                locale="en-US",
                timezone_id="America/New_York",
            )
            context.add_init_script(self.STEALTH_JS)
            page = context.new_page()
            page.set_extra_http_headers(HTTP_HEADERS)
            owns_context = True

        try:
            emails: Set[str] = set()
            visited: Set[str] = set()
            first = self._browser_load(page, url)
            emails.update(first["emails"])
            visited.add(self._url_key(first["final_url"]))
            visited.add(self._url_key(url))

            base = first["base"]
            if not base:
                return emails

            discovered_primary = self._discover_contact_urls(
                first["html"], first["final_url"], only_contact=True
            )
            discovered_all = self._discover_contact_urls(
                first["html"], first["final_url"]
            )
            candidates = (
                discovered_primary
                + [base + path for path in self.EXTRA_PATHS]
                + discovered_all
            )
            candidates = self._dedupe_urls(candidates, visited)

            pages_visited = 1
            for page_url in candidates:
                if pages_visited >= max_pages:
                    break
                key = self._url_key(page_url)
                if key in visited:
                    continue
                visited.add(key)
                result = self._browser_load(page, page_url)
                pages_visited += 1
                emails.update(result["emails"])
                if self.delay_seconds > 0:
                    time.sleep(self.delay_seconds)

            return emails
        finally:
            try:
                if owns_context and context is not None:
                    context.close()
                elif page is not None:
                    page.close()
            except Exception:
                pass

    def _pick_best(self, emails: Set[str]) -> Optional[str]:
        """Rank and return the best email address."""
        if not emails:
            return None

        emails = {e.lower() for e in emails}

        def is_generic(email: str) -> bool:
            local = email.split("@")[0]
            return local in self.GENERIC_LOCALS

        specific = [e for e in emails if not is_generic(e)]
        candidates = specific if specific else list(emails)

        # Prefer addresses with a dot in the local part (firstname.lastname),
        # then shorter addresses.
        def sort_key(email: str):
            local = email.split("@")[0]
            return (not ("." in local), len(email), email)

        candidates.sort(key=sort_key)
        return candidates[0]
