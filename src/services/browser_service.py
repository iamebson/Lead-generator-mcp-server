"""
Browser automation service using Playwright.

Stealth-hardened to avoid Google Maps bot detection, with geolocation
and stable role/aria-label based selectors.
"""

import random
import time
from typing import Optional

from playwright.sync_api import sync_playwright, Page, Browser, Playwright, BrowserContext
from tqdm import tqdm

from src.utils.constants import (
    USER_AGENTS,
    GOOGLE_MAPS_BASE_URL,
    SELECTORS,
    DEFAULT_VIEWPORT,
    HTTP_HEADERS,
    SCROLL_CONFIG,
)
from src.utils.helpers import add_random_delay, encode_search_query, ensure_writable_temp_dir
from src.utils.logger import get_logger

logger = get_logger(__name__)

STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
window.chrome = { runtime: {} };
"""


class BrowserManager:
    """Manages browser lifecycle and navigation."""

    def __init__(self, headless: bool = True, slow_mo: int = 50):
        self.headless = headless
        self.slow_mo = slow_mo
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.last_query: Optional[str] = None

    def start(self) -> None:
        """Initialize and start the Playwright browser with stealth settings."""
        temp_dir = ensure_writable_temp_dir()
        logger.debug("Playwright temp directory: %s", temp_dir)
        self.playwright = sync_playwright().start()

        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-web-security",
            "--disable-dev-shm-usage",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-default-apps",
            "--disable-translate",
            "--disable-background-networking",
            "--disable-sync",
            "--metrics-recording-only",
            "--mute-audio",
        ]

        self.browser = self.playwright.chromium.launch(
            headless=self.headless,
            slow_mo=self.slow_mo,
            args=launch_args,
        )

        # Use a persistent context with a real user data dir so cookies/profile persist
        self.context = self.browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            viewport=DEFAULT_VIEWPORT,
            locale="en-US",
            timezone_id="America/New_York",
            geolocation={"latitude": 40.7128, "longitude": -74.0060},  # NYC default
            permissions=["geolocation"],
        )

        self.context.add_init_script(STEALTH_JS)
        self.page = self.context.new_page()
        self.page.set_extra_http_headers(HTTP_HEADERS)

        logger.info("Browser started (headless=%s)", self.headless)

    def close(self) -> None:
        """Close the browser and clean up resources."""
        try:
            if self.page:
                self.page.close()
        except Exception:
            pass
        try:
            if self.context:
                self.context.close()
        except Exception:
            pass
        try:
            if self.browser:
                self.browser.close()
        except Exception:
            pass
        try:
            if self.playwright:
                self.playwright.stop()
        except Exception:
            pass

    def _handle_cookie_consent(self) -> None:
        """Handle the Google Maps cookie consent dialog by accepting or rejecting cookies."""
        logger = get_logger(__name__)

        # Common selectors for accept/reject cookie buttons across Google regions/languages
        accept_selectors = [
            'button[aria-label*="Accept all"]',
            'button[aria-label*="Accept"]',
            'button:has-text("Accept all")',
            'button:has-text("I agree")',
            '[aria-label="Accept all"]',
            'button[jsaction*="consent"]',
        ]
        reject_selectors = [
            'button[aria-label*="Reject all"]',
            'button:has-text("Reject all")',
            'button:has-text("Decline")',
            'button[aria-label="Reject all"]',
            'button[jsaction*="consent"]',
        ]

        # Give the consent dialog a moment to render
        time.sleep(1.5)

        for selectors, action in [(accept_selectors, "accept"), (reject_selectors, "reject")]:
            for selector in selectors:
                try:
                    loc = self.page.locator(selector).first
                    if loc.count() > 0 and loc.is_visible(timeout=1000):
                        loc.click(timeout=3000)
                        logger.info("Clicked '%s' cookie consent (%s)", action, selector)
                        # Wait for the dialog to disappear
                        time.sleep(1.0)
                        return
                except Exception:
                    continue

        # Fallback: try pressing Escape / clicking anywhere to dismiss
        try:
            self.page.keyboard.press("Escape")
            logger.info("Dismissed cookie dialog via Escape")
        except Exception:
            pass
        logger.debug("No cookie consent dialog found")

    def navigate_to_search(self, query: str, max_retries: int = 3) -> bool:
        """Navigate to Google Maps and enter the search query with retry logic."""
        logger = get_logger(__name__)

        encoded_query = encode_search_query(query)
        url = f"{GOOGLE_MAPS_BASE_URL}{encoded_query}"

        for attempt in range(max_retries):
            try:
                logger.info("Navigating to Google Maps (attempt %d/%d)", attempt + 1, max_retries)
                self.page.goto(url, timeout=60000, wait_until="domcontentloaded")
                self.last_query = query

                # Handle the cookie consent dialog before waiting for results
                self._handle_cookie_consent()

                # Wait for the results feed to appear (stable role-based selector)
                self.page.wait_for_selector(SELECTORS['results_feed'], timeout=30000)
                logger.info("Successfully navigated to search results")
                return True

            except Exception as e:
                logger.warning("Navigation attempt %d failed: %s", attempt + 1, e)
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 5
                    logger.info("Retrying in %d seconds...", wait_time)
                    time.sleep(wait_time)
                else:
                    logger.error("Failed to navigate after %d attempts", max_retries)
                    return False

        return False

    def scroll_results_container(self, max_results: int = 100) -> int:
        """Scroll through results to load more businesses."""
        logger = get_logger(__name__)

        results_selector = SELECTORS['results_feed']

        if not self.page.query_selector(results_selector):
            return 0

        previous_count = 0
        consecutive_same_count = 0
        scroll_iteration = 0

        with tqdm(total=max_results, desc="Loading results") as pbar:
            while scroll_iteration < SCROLL_CONFIG['max_attempts']:
                results = self.page.query_selector_all(SELECTORS['business_link'])
                current_count = len(results)

                if current_count > previous_count:
                    pbar.update(current_count - previous_count)
                    logger.debug("Loaded %d results so far", current_count)
                    previous_count = current_count
                    consecutive_same_count = 0
                else:
                    consecutive_same_count += 1

                if current_count >= max_results:
                    logger.info("Reached target of %d results", max_results)
                    break

                if consecutive_same_count >= SCROLL_CONFIG['consecutive_same_count_limit']:
                    logger.info("No new results after %d attempts. Stopping at %d results.", consecutive_same_count, current_count)
                    break

                try:
                    for _ in range(3):
                        self.page.evaluate(f'''
                            const container = document.querySelector('{results_selector}');
                            if (container) {{
                                container.scrollTop = container.scrollHeight;
                            }}
                        ''')
                        time.sleep(0.3)
                except Exception as e:
                    logger.debug("Scroll error: %s", e)

                time.sleep(
                    SCROLL_CONFIG['pause_time'] +
                    random.uniform(SCROLL_CONFIG['random_delay_min'], SCROLL_CONFIG['random_delay_max'])
                )

                scroll_iteration += 1

        return previous_count

    def get_business_links(self, max_results: int) -> list:
        """Get list of business links from search results."""
        business_links = self.page.query_selector_all(SELECTORS['business_link'])
        return business_links[:max_results]

    def navigate_back(self) -> None:
        """Navigate back to the previous page."""
        self.page.evaluate('window.history.back()')
        self.page.wait_for_selector(SELECTORS['business_link'], timeout=10000)
