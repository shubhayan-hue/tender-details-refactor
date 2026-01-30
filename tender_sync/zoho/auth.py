"""
Zoho CRM OAuth authentication.
"""

import logging
import time
from typing import Optional
from functools import wraps

import requests

from ..core.config import zoho_config

logger = logging.getLogger('tender_sync.zoho.auth')

# Token cache
_access_token: Optional[str] = None
_token_expiry: float = 0


def retry_with_backoff(max_retries: int = 3, base_delay: float = 1.0):
    """Decorator for retrying failed requests with exponential backoff."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except requests.exceptions.RequestException as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        delay = base_delay * (2 ** attempt)
                        logger.warning(
                            f"Request failed, retry {attempt + 1}/{max_retries} in {delay}s: {str(e)[:100]}"
                        )
                        time.sleep(delay)
                    else:
                        logger.error(f"Request failed after {max_retries} attempts: {str(e)[:200]}")
            raise last_exception
        return wrapper
    return decorator


@retry_with_backoff()
def refresh_access_token() -> str:
    """
    Get a new access token using the refresh token.

    Returns:
        Access token string

    Raises:
        Exception: If authentication fails
    """
    global _access_token, _token_expiry

    if not zoho_config.is_configured():
        raise ValueError("Zoho credentials not configured")

    response = requests.post(
        zoho_config.auth_url,
        data={
            'refresh_token': zoho_config.refresh_token,
            'client_id': zoho_config.client_id,
            'client_secret': zoho_config.client_secret,
            'grant_type': 'refresh_token'
        },
        timeout=30
    )

    data = response.json()

    if 'access_token' not in data:
        error = data.get('error', 'Unknown error')
        raise Exception(f"Failed to get access token: {error}")

    _access_token = data['access_token']
    # Token typically valid for 1 hour, set expiry at 50 minutes
    _token_expiry = time.time() + 3000

    logger.info("Zoho access token refreshed")
    return _access_token


def get_access_token() -> str:
    """
    Get a valid access token, refreshing if necessary.

    Returns:
        Access token string
    """
    global _access_token, _token_expiry

    if _access_token and time.time() < _token_expiry:
        return _access_token

    return refresh_access_token()


def get_auth_headers() -> dict:
    """
    Get HTTP headers for Zoho API requests.

    Returns:
        Dict with Authorization header
    """
    token = get_access_token()
    return {
        'Authorization': f'Zoho-oauthtoken {token}',
        'Content-Type': 'application/json'
    }


def invalidate_token():
    """Invalidate the cached token (e.g., after 401 response)."""
    global _access_token, _token_expiry
    _access_token = None
    _token_expiry = 0
    logger.info("Token cache invalidated")
