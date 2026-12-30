"""
Data validation service for business information.
"""

from typing import Dict, List
import urllib3

import phonenumbers
import requests
from tqdm import tqdm

from src.utils.constants import VALIDATION_CONFIG
from src.utils.helpers import extract_digits, normalize_url

# Suppress only the single InsecureRequestWarning from urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class ValidationService:
    """Validates and enhances scraped business data."""
    
    def validate_phone_number(self, phone: str) -> tuple[str, bool]:
        """
        Validate and format phone number.

        Handles:
          - International numbers (with leading '+') -> parsed region-free.
          - Local numbers -> parsed with the configured default country,
            falling back to Nigeria ('NG') so local Lagos numbers validate.

        Args:
            phone: Raw phone number string

        Returns:
            tuple: (formatted_phone, is_valid)
        """
        if phone == "N/A":
            return phone, False

        try:
            # If the raw string has a '+', it's international (country code included)
            is_international = "+" in phone

            # Parse regions to try: international first if '+', else default then NG
            regions = [None] if is_international else [
                VALIDATION_CONFIG['default_country_code'],
                'NG',
            ]

            digits = extract_digits(phone)

            for region in regions:
                try:
                    parsed_number = phonenumbers.parse(digits, region)
                    if phonenumbers.is_valid_number(parsed_number):
                        formatted = phonenumbers.format_number(
                            parsed_number,
                            phonenumbers.PhoneNumberFormat.INTERNATIONAL
                        )
                        return formatted, True
                except Exception:
                    continue

            return phone, False
        except Exception:
            return phone, False
    
    def validate_website(self, url: str) -> bool:
        """
        Check if website URL is valid and accessible.

        A URL that responds is treated as live. Status codes 401/403/429 mean
        the server is reachable but blocking automated clients, so they count
        as a real website rather than "no website".
        """
        if url is None or url == "N/A" or not str(url).strip():
            return False

        normalized_url = normalize_url(str(url).strip())

        headers = {
            'User-Agent': (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
            ),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Connection': 'keep-alive',
        }

        def _reachable(status_code: int) -> bool:
            return status_code < 400 or status_code in (401, 403, 429)

        # Try HEAD request first (faster)
        try:
            response = requests.head(
                normalized_url,
                timeout=VALIDATION_CONFIG['website_timeout'],
                headers=headers,
                allow_redirects=True,
                verify=True,
            )
            if _reachable(response.status_code):
                return True
            if response.status_code in (404, 405, 501):
                raise requests.exceptions.RequestException("HEAD not supported, trying GET")
        except Exception:
            pass

        # Fallback to GET request if HEAD fails
        try:
            response = requests.get(
                normalized_url,
                timeout=VALIDATION_CONFIG['website_timeout'] + 5,
                headers=headers,
                allow_redirects=True,
                verify=True,
                stream=True,
            )
            status = response.status_code
            response.close()
            if _reachable(status):
                return True
        except Exception:
            pass

        # Last resort: retry without SSL verification (some sites have cert issues)
        try:
            response = requests.get(
                normalized_url,
                timeout=VALIDATION_CONFIG['website_timeout'] + 5,
                headers=headers,
                allow_redirects=True,
                verify=False,
                stream=True,
            )
            status = response.status_code
            response.close()
            return _reachable(status)
        except Exception:
            return False
    
    def validate_business(self, business_data: Dict) -> Dict:
        """
        Validate all fields of a business.
        
        Args:
            business_data: Raw business data dictionary
            
        Returns:
            dict: Validated business data with validation flags
        """
        validated = business_data.copy()
        
        validated['phone'], validated['phone_valid'] = self.validate_phone_number(
            business_data.get('phone', 'N/A')
        )
        
        validated['website_valid'] = self.validate_website(
            business_data.get('website', 'N/A')
        )
        
        return validated
    
    def validate_batch(self, businesses: List[Dict]) -> List[Dict]:
        """
        Validate a batch of businesses.
        
        Args:
            businesses: List of business data dictionaries
            
        Returns:
            list: List of validated business dictionaries
        """
        validated_businesses = []
        
        for business in tqdm(businesses, desc="Validating data"):
            validated = self.validate_business(business)
            validated_businesses.append(validated)
        
        return validated_businesses
