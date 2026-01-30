"""
Text processing utilities for Tender Sync.
Handles company name normalization and deduplication key generation.
"""

import re
from typing import Optional
from datetime import datetime, date


def clean_name(name: str) -> str:
    """
    Normalize company name for display.

    Transforms:
        M/S ABC PVT LTD -> ABC PRIVATE LIMITED

    Args:
        name: Raw company name

    Returns:
        Normalized uppercase name
    """
    if not name:
        return ""

    s = str(name)

    # Order matters - process in sequence
    patterns = [
        (r'(?i)\bM[\/\.\- ]*S\b', ''),           # Remove M/S variants
        (r'(?i),', ''),                           # Remove commas
        (r'(?i)\s*\.\s*', ' '),                  # Dots to spaces
        (r'(?i)\bPVT\s*LTD\b', 'Private Limited'),
        (r'(?i)\bPVT\b', 'Private'),
        (r'(?i)\bLTD\b', 'Limited'),
        (r'(?i)\bCO\b', 'Company'),
        (r'(?i)&', 'and'),
        (r'\(', ' '),
        (r'\)', ' '),
        (r'\s+', ' '),                            # Multiple spaces to single
        (r'\s+-\s+', '-'),                        # Normalize dashes
    ]

    for pattern, replacement in patterns:
        s = re.sub(pattern, replacement, s)

    return s.strip().upper()


def generate_match_key(name: str) -> str:
    """
    Generate deduplication key for matching companies.

    This is a conservative algorithm that:
    - Preserves honorifics like Shri, Sri, Shree distinctively
    - Singularizes suffixes ONLY at the end
    - Keeps LLP and Company markers
    - Removes legal markers (Pvt Ltd) only from the end

    Args:
        name: Company name (raw or cleaned)

    Returns:
        Lowercase alphanumeric key for matching
    """
    if not name:
        return ""

    s = str(name).lower().strip()

    # 1. Remove M/S and variants from the start only
    s = re.sub(r'^(m/s|m/s\.|m\.s\.|ms|m\.s)\b', '', s).strip()

    # 2. Cleanup symbols but KEEP spaces for word boundaries during processing
    s = re.sub(r'[.,\-&()\/]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()

    # 3. Remove legal suffixes ONLY if they appear at the very END
    s = re.sub(r'\b(pvt ltd|private limited|p ltd|pvt|ltd|p\.ltd|p\. ltd|private)\s*$', '', s).strip()

    # 4. Standardize suffixes ONLY if they appear at the very END
    suffix_patterns = [
        (r'enterprises$', 'enterprise'),
        (r'constructions$', 'construction'),
        (r'developers$', 'developer'),
        (r'infrastructures$', 'infrastructure'),
        (r'enterprise$', 'enterprise'),
        (r'construction$', 'construction'),
        (r'developer$', 'developer'),
        (r'infrastructure$', 'infrastructure'),
    ]

    for pattern, replacement in suffix_patterns:
        s = re.sub(pattern, replacement, s)

    # 5. Final cleanup - remove all remaining spaces and special chars
    # Note: Honorifics (shri), LLP, and Company names remain untouched
    return re.sub(r'[^a-zA-Z0-9]', '', s)


def format_value_display(value) -> str:
    """
    Format monetary value for display.

    Args:
        value: Numeric value

    Returns:
        Formatted string like "Rs.15.2 Cr" or "Rs.50 L"
    """
    if not value or value == 0:
        return "Rs.0"

    value = float(value)

    if value >= 10000000:  # 1 Crore
        return f"Rs.{value/10000000:.1f} Cr"
    elif value >= 100000:  # 1 Lakh
        return f"Rs.{value/100000:.1f} L"
    else:
        return f"Rs.{value:,.0f}"


def format_contract_date(dt) -> str:
    """
    Format date for display.

    Args:
        dt: Date object or string

    Returns:
        Formatted string like "15-Jan-2024"
    """
    if not dt:
        return "No Date"

    if hasattr(dt, 'strftime'):
        return dt.strftime('%d-%b-%Y')

    try:
        return datetime.strptime(str(dt), '%Y-%m-%d').strftime('%d-%b-%Y')
    except (ValueError, TypeError):
        return str(dt)


def parse_date(value: str) -> Optional[date]:
    """
    Parse date string in various formats.

    Args:
        value: Date string (DD-MM-YYYY or YYYY-MM-DD)

    Returns:
        date object or None
    """
    if not value:
        return None

    formats = ['%d-%m-%Y', '%Y-%m-%d', '%d/%m/%Y']

    for fmt in formats:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except (ValueError, AttributeError):
            continue

    return None


def clean_numeric(value: str) -> Optional[float]:
    """
    Extract numeric value from string.

    Args:
        value: String potentially containing a number

    Returns:
        Float value or None
    """
    if not value:
        return None

    # Remove commas and find numeric pattern
    match = re.search(r'([0-9]+\.?[0-9]*)', str(value).replace(',', '').strip())
    return float(match.group(1)) if match else None


def truncate(text: str, max_length: int, suffix: str = '...') -> str:
    """
    Truncate text to maximum length.

    Args:
        text: Text to truncate
        max_length: Maximum length
        suffix: Suffix to add if truncated

    Returns:
        Truncated text
    """
    if not text or len(text) <= max_length:
        return text or ''

    return text[:max_length - len(suffix)] + suffix


def validate_company_name(name: str) -> list:
    """
    Validate a company name for sync.

    Args:
        name: Company name to validate

    Returns:
        List of validation errors (empty if valid)
    """
    errors = []

    if not name:
        errors.append("Name is empty")
        return errors

    name = str(name).strip()

    if len(name) < 2:
        errors.append("Name too short (< 2 characters)")

    if len(name) > 500:
        errors.append("Name too long (> 500 characters)")

    # Check for suspicious patterns
    if re.match(r'^[0-9\s]+$', name):
        errors.append("Name contains only numbers")

    return errors
