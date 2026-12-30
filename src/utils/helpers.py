"""
Helper utility functions.
"""

import os
import random
import re
import tempfile
import time
from typing import Optional


def _dir_is_writable(path: str) -> bool:
    """Return True if a temporary directory can be created and removed in ``path``."""
    try:
        os.makedirs(path, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path, prefix="lg-probe-"):
            pass
        return True
    except Exception:
        return False


def ensure_writable_temp_dir() -> str:
    """
    Make sure TEMP/TMP point at a writable directory before Playwright starts.

    Playwright creates its driver/artifact temp directories from the process
    TEMP/TMP environment. On restricted Windows environments (sandboxed shells,
    locked-down service accounts) the default temp folder can reject mkdtemp
    with EPERM, which makes every browser launch fail. When that happens we
    fall back to a project-local ``.tmp`` folder and point TEMP/TMP there.
    """
    current = os.environ.get("TEMP") or os.environ.get("TMP") or tempfile.gettempdir()

    if current and _dir_is_writable(current):
        return current

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    fallback = os.path.join(project_root, ".tmp")
    if _dir_is_writable(fallback):
        os.environ["TEMP"] = fallback
        os.environ["TMP"] = fallback
        tempfile.tempdir = fallback
        return fallback

    # Nothing writable found; leave the environment untouched and let the
    # caller surface the real error.
    return current


def add_random_delay(min_seconds: float = 1.0, max_seconds: float = 3.0) -> None:
    """Add a random delay to simulate human behavior."""
    time.sleep(random.uniform(min_seconds, max_seconds))


def clean_text(text: str) -> str:
    """Clean and normalize text by removing extra whitespace."""
    return re.sub(r'\s{2,}', ' ', text).strip()


def extract_number_from_text(text: str) -> Optional[str]:
    """Extract numeric value from text string."""
    match = re.search(r'(\d+(?:,\d+)*)', text)
    if match:
        return match.group(1).replace(',', '')
    return None


def extract_rating_from_label(aria_label: str) -> Optional[str]:
    """Extract a rating from aria-label or short text (e.g. '4.6 stars', '4,5 stars', '4 stars')."""
    if not aria_label:
        return None
    match = re.search(r'(\d+(?:[.,]\d+)?)\s*stars?\b', aria_label, re.IGNORECASE)
    if match:
        return match.group(1).replace(',', '.')
    match = re.search(r'(\d+[.,]\d+)', aria_label)
    if match:
        return match.group(1).replace(',', '.')
    return None


def encode_search_query(query: str) -> str:
    """Encode search query for URL."""
    return query.replace(' ', '+')


def extract_digits(text: str) -> str:
    """Extract only digits from text."""
    return re.sub(r'\D', '', text)


def is_valid_url(url: str) -> bool:
    """Check if URL has valid format."""
    return url.startswith(('http://', 'https://'))


def normalize_url(url: str) -> str:
    """Normalize URL by stripping whitespace and adding https:// if missing."""
    if not url:
        return url
    url = str(url).strip()
    if not url.startswith(('http://', 'https://')):
        return 'https://' + url
    return url
