"""
LinkedIn Scraper Module.

Extracts company and people data from LinkedIn using Playwright browser automation.
Includes anti-detection measures and stealth configuration to avoid LinkedIn bot detection.
"""

import random
import time
import re
import json
from typing import Optional, List, Dict, Any

from playwright.sync_api import sync_playwright, Page, Browser, Playwright, BrowserContext

from src.utils.logger import get_logger
from src.utils.helpers import add_random_delay, clean_text, extract_number_from_text, ensure_writable_temp_dir

logger = get_logger(__name__)

# LinkedIn stealth script to hide automation markers
LINKEDIN_STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
window.chrome = { runtime: {} };
Object.defineProperty(navigator, 'permissions', {
  query: () => Promise.resolve({ state: 'granted' })
});
"""


class LinkedInScraper:
    """
    Scrapes LinkedIn company profiles and people profiles.

    Features:
    - Company profile extraction (name, description, industry, size, location, website, etc.)
    - People profile extraction (name, title, company, location, experience, etc.)
    - Search results scraping (companies and people by keyword)
    - Anti-detection with stealth JS and human-like delays
    """

    def __init__(
        self,
        headless: bool = True,
        slow_mo: int = 100,
        linkedin_email: Optional[str] = None,
        linkedin_password: Optional[str] = None,
    ):
        """
        Initialize the LinkedIn scraper.

        Args:
            headless: Run browser in headless mode
            slow_mo: Slow down operations by specified milliseconds
            linkedin_email: LinkedIn email for login (optional, for authenticated scraping)
            linkedin_password: LinkedIn password for login (optional)
        """
        self.headless = headless
        self.slow_mo = slow_mo
        self.linkedin_email = linkedin_email
        self.linkedin_password = linkedin_password
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.is_logged_in = False

    def start(self) -> None:
        """Initialize and start the Playwright browser with stealth settings."""
        ensure_writable_temp_dir()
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

        user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
        ]

        self.browser = self.playwright.chromium.launch(
            headless=self.headless,
            slow_mo=self.slow_mo,
            args=launch_args,
        )

        self.context = self.browser.new_context(
            user_agent=random.choice(user_agents),
            viewport={"width": 1366, "height": 768},
            locale="en-US",
            timezone_id="America/New_York",
        )

        self.context.add_init_script(LINKEDIN_STEALTH_JS)
        self.page = self.context.new_page()

        logger.info("LinkedIn browser started (headless=%s)", self.headless)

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

    def login(self) -> bool:
        """
        Log in to LinkedIn using provided credentials.

        Returns:
            bool: True if login successful, False otherwise
        """
        if not self.linkedin_email or not self.linkedin_password:
            logger.warning("No LinkedIn credentials provided. Skipping login.")
            return False

        try:
            logger.info("Navigating to LinkedIn login page...")
            self.page.goto("https://www.linkedin.com/login", timeout=60000, wait_until="domcontentloaded")
            add_random_delay(2.0, 4.0)

            # Fill email
            email_selector = 'input[id="username"]'
            self.page.wait_for_selector(email_selector, timeout=10000)
            self.page.fill(email_selector, self.linkedin_email)
            add_random_delay(0.5, 1.5)

            # Fill password
            password_selector = 'input[id="password"]'
            self.page.fill(password_selector, self.linkedin_password)
            add_random_delay(0.5, 1.5)

            # Click sign in
            signin_selector = 'button[type="submit"]'
            self.page.click(signin_selector)
            add_random_delay(3.0, 5.0)

            # Check if login succeeded
            current_url = self.page.url
            if "feed" in current_url or "mynetwork" in current_url:
                self.is_logged_in = True
                logger.info("LinkedIn login successful")
                return True
            elif "checkpoint" in current_url or "challenge" in current_url:
                logger.warning("LinkedIn login requires verification (checkpoint/challenge)")
                return False
            else:
                logger.warning("LinkedIn login may have failed. Current URL: %s", current_url)
                return False

        except Exception as e:
            logger.error("LinkedIn login failed: %s", e)
            return False

    def search_companies(
        self,
        query: str,
        max_results: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Search for companies on LinkedIn.

        Args:
            query: Search query (e.g., "software companies in Lagos")
            max_results: Maximum number of results to return

        Returns:
            list: List of company data dictionaries
        """
        results: List[Dict[str, Any]] = []

        try:
            self.start()

            if self.linkedin_email and self.linkedin_password:
                self.login()

            # Navigate to LinkedIn company search
            encoded_query = query.replace(" ", "%20")
            search_url = f"https://www.linkedin.com/search/results/companies/?keywords={encoded_query}"
            logger.info("Searching LinkedIn companies: %s", search_url)

            self.page.goto(search_url, timeout=60000, wait_until="domcontentloaded")
            add_random_delay(3.0, 5.0)

            # Wait for search results to load
            self.page.wait_for_selector(
                '.entity-result__item, .search-result__info', timeout=30000
            )

            # Scroll to load more results
            previous_count = 0
            scroll_attempts = 0
            max_scrolls = 10

            while scroll_attempts < max_scrolls:
                company_cards = self.page.query_selector_all(
                    '.entity-result__item, .search-result__info'
                )
                current_count = len(company_cards)

                if current_count >= max_results:
                    break

                if current_count == previous_count:
                    scroll_attempts += 1
                else:
                    previous_count = current_count
                    scroll_attempts = 0

                # Scroll down
                self.page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
                add_random_delay(2.0, 4.0)

            # Extract company links
            company_links = self.page.query_selector_all(
                'a[href*="/company/"]:not([href*="/company/"]) , a[href*="/company/"][href*="/"]'
            )

            # Deduplicate and filter company profile URLs
            company_urls: List[str] = []
            seen = set()
            for link in company_links:
                href = link.get_attribute("href")
                if href and "/company/" in href:
                    # Clean the URL
                    company_url = href.split("?")[0]
                    if company_url not in seen:
                        seen.add(company_url)
                        company_urls.append(company_url)

            logger.info("Found %d company URLs", len(company_urls))

            # Scrape each company profile
            for i, company_url in enumerate(company_urls[:max_results]):
                try:
                    logger.info(
                        "Scraping company %d/%d: %s", i + 1, len(company_urls), company_url
                    )
                    company_data = self.scrape_company(company_url)
                    if company_data:
                        results.append(company_data)
                    add_random_delay(2.0, 4.0)
                except Exception as e:
                    logger.error("Failed to scrape company %s: %s", company_url, e)
                    continue

        except Exception as e:
            logger.error("LinkedIn company search failed: %s", e)
        finally:
            self.close()

        return results

    def scrape_company(self, company_url: str) -> Optional[Dict[str, Any]]:
        """
        Scrape a single LinkedIn company profile.

        Args:
            company_url: LinkedIn company URL

        Returns:
            dict: Company data or None if extraction fails
        """
        try:
            self.page.goto(company_url, timeout=60000, wait_until="domcontentloaded")
            add_random_delay(3.0, 5.0)

            # Wait for page to load
            self.page.wait_for_selector(
                'h1, .org-top-card__name, .topcard__title', timeout=15000
            )

            company_data: Dict[str, Any] = {
                "name": self._extract_text('h1, .org-top-card__name, .topcard__title'),
                "linkedin_url": company_url,
                "description": self._extract_text(
                    '.org-top-card-summary__tagline, .break-whitespace, [data-test="about-us__description"]'
                ),
                "industry": self._extract_text(
                    '.org-top-card__primary-info__industry, .org-top-card-summary-info-list__info-item'
                ),
                "company_size": self._extract_text(
                    '.org-top-card-summary-info-list__info-item, .org-company-employees-summary__text'
                ),
                "location": self._extract_text(
                    '.org-top-card-summary__headquarters, .topcard__location'
                ),
                "website": self._extract_attribute(
                    'a[href*="http"]:not([href*="linkedin.com"])', "href"
                ),
                "founded": self._extract_text(
                    '.org-top-card-summary-info-list__info-item, .org-company-founded-date'
                ),
                "specialties": self._extract_text(
                    '.org-top-card-summary__specialties, .org-page-details__definition-text'
                ),
                "source": "linkedin",
            }

            # Clean up empty values
            company_data = {k: v for k, v in company_data.items() if v != "N/A" and v != ""}

            logger.info("Scraped company: %s", company_data.get("name", "Unknown"))
            return company_data

        except Exception as e:
            logger.error("Failed to scrape company %s: %s", company_url, e)
            return None

    def scrape_person(self, person_url: str) -> Optional[Dict[str, Any]]:
        """
        Scrape a single LinkedIn person profile.

        Args:
            person_url: LinkedIn person URL

        Returns:
            dict: Person data or None if extraction fails
        """
        try:
            self.page.goto(person_url, timeout=60000, wait_until="domcontentloaded")
            add_random_delay(3.0, 5.0)

            self.page.wait_for_selector(
                'h1, .pv-text-details__left-panel__name, .text-heading-xlarge', timeout=15000
            )

            person_data: Dict[str, Any] = {
                "name": self._extract_text(
                    'h1, .pv-text-details__left-panel__name, .text-heading-xlarge'
                ),
                "headline": self._extract_text(
                    '.pv-text-details__left-panel__sub-headline, .text-body-medium.break-words'
                ),
                "linkedin_url": person_url,
                "location": self._extract_text(
                    '.pv-text-details__left-panel__home-location, .text-body-small.inline.t-black--light.break-words'
                ),
                "current_company": self._extract_text(
                    '.pv-entity__company-name, .experience-item__title, [data-test="positions__position-item"] .t-16'
                ),
                "industry": self._extract_text(
                    '.pv-text-details__left-panel__industry, .text-body-small.inline.t-black--light.break-words'
                ),
                "source": "linkedin",
            }

            person_data = {k: v for k, v in person_data.items() if v != "N/A" and v != ""}

            logger.info("Scraped person: %s", person_data.get("name", "Unknown"))
            return person_data

        except Exception as e:
            logger.error("Failed to scrape person %s: %s", person_url, e)
            return None

    def search_people(
        self,
        query: str,
        max_results: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Search for people on LinkedIn.

        Args:
            query: Search query (e.g., "CEO software company Lagos")
            max_results: Maximum number of results to return

        Returns:
            list: List of person data dictionaries
        """
        results: List[Dict[str, Any]] = []

        try:
            self.start()

            if self.linkedin_email and self.linkedin_password:
                self.login()

            encoded_query = query.replace(" ", "%20")
            search_url = f"https://www.linkedin.com/search/results/people/?keywords={encoded_query}"
            logger.info("Searching LinkedIn people: %s", search_url)

            self.page.goto(search_url, timeout=60000, wait_until="domcontentloaded")
            add_random_delay(3.0, 5.0)

            self.page.wait_for_selector(
                '.entity-result__item, .search-result__info', timeout=30000
            )

            # Scroll to load more results
            previous_count = 0
            scroll_attempts = 0
            max_scrolls = 10

            while scroll_attempts < max_scrolls:
                people_cards = self.page.query_selector_all(
                    '.entity-result__item, .search-result__info'
                )
                current_count = len(people_cards)

                if current_count >= max_results:
                    break

                if current_count == previous_count:
                    scroll_attempts += 1
                else:
                    previous_count = current_count
                    scroll_attempts = 0

                self.page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
                add_random_delay(2.0, 4.0)

            # Extract person links
            person_links = self.page.query_selector_all(
                'a[href*="/in/"]'
            )

            person_urls: List[str] = []
            seen = set()
            for link in person_links:
                href = link.get_attribute("href")
                if href and "/in/" in href:
                    person_url = href.split("?")[0]
                    if person_url not in seen:
                        seen.add(person_url)
                        person_urls.append(person_url)

            logger.info("Found %d person URLs", len(person_urls))

            for i, person_url in enumerate(person_urls[:max_results]):
                try:
                    logger.info(
                        "Scraping person %d/%d: %s", i + 1, len(person_urls), person_url
                    )
                    person_data = self.scrape_person(person_url)
                    if person_data:
                        results.append(person_data)
                    add_random_delay(2.0, 4.0)
                except Exception as e:
                    logger.error("Failed to scrape person %s: %s", person_url, e)
                    continue

        except Exception as e:
            logger.error("LinkedIn people search failed: %s", e)
        finally:
            self.close()

        return results

    def _extract_text(self, selector: str) -> str:
        """Extract text content from a selector."""
        try:
            element = self.page.query_selector(selector)
            if element:
                text = element.inner_text()
                return clean_text(text) if text else "N/A"
        except Exception:
            pass
        return "N/A"

    def _extract_attribute(self, selector: str, attribute: str) -> str:
        """Extract an attribute value from a selector."""
        try:
            element = self.page.query_selector(selector)
            if element:
                value = element.get_attribute(attribute)
                return value if value else "N/A"
        except Exception:
            pass
        return "N/A"

    def scrape_companies_batch(
        self,
        queries: List[str],
        max_results_per_query: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Scrape companies for multiple search queries.

        Args:
            queries: List of search queries
            max_results_per_query: Max results per query

        Returns:
            list: Combined list of company data
        """
        all_results: List[Dict[str, Any]] = []

        for query in queries:
            logger.info("Processing query: %s", query)
            results = self.search_companies(query, max_results=max_results_per_query)
            all_results.extend(results)
            add_random_delay(3.0, 5.0)

        return all_results