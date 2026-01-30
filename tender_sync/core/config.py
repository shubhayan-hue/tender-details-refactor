"""
Configuration management for Tender Sync.
Supports loading from:
1. Environment variables (.env file)
2. GCP Secret Manager (for production)
"""

import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Load .env file from project root
env_path = Path(__file__).parent.parent.parent / '.env'
load_dotenv(env_path)


def get_secret(key: str, default: Optional[str] = None) -> Optional[str]:
    """
    Get a configuration value from environment or GCP Secret Manager.

    Priority:
    1. Environment variable
    2. GCP Secret Manager (if GOOGLE_CLOUD_PROJECT is set)
    3. Default value
    """
    # 1. Try environment variable first
    value = os.environ.get(key)
    if value:
        return value

    # 2. Try GCP Secret Manager
    project_id = os.environ.get("GOOGLE_CLOUD_PROJECT")
    if project_id:
        try:
            from google.cloud import secretmanager
            client = secretmanager.SecretManagerServiceClient()
            name = f"projects/{project_id}/secrets/{key}/versions/latest"
            response = client.access_secret_version(request={"name": name})
            return response.payload.data.decode("UTF-8")
        except Exception:
            pass

    return default


class DatabaseConfig:
    """MySQL database configuration."""

    def __init__(self):
        self.host = get_secret('DB_HOST')
        self.user = get_secret('DB_USER')
        self.password = get_secret('DB_PASS')
        self.database = get_secret('DB_NAME')
        self.charset = 'utf8mb4'
        self.pool_size = 10
        self.connect_timeout = 10

    def to_dict(self) -> dict:
        """Return config as dictionary for mysql.connector."""
        return {
            'host': self.host,
            'user': self.user,
            'password': self.password,
            'database': self.database,
            'charset': self.charset,
            'connect_timeout': self.connect_timeout,
        }

    def to_pool_dict(self) -> dict:
        """Return config for connection pooling."""
        config = self.to_dict()
        config['pool_name'] = 'tender_sync_pool'
        config['pool_size'] = self.pool_size
        config['collation'] = 'utf8mb4_unicode_ci'
        return config


class ZohoConfig:
    """Zoho CRM API configuration."""

    def __init__(self):
        self.client_id = get_secret('ZOHO_CLIENT_ID')
        self.client_secret = get_secret('ZOHO_CLIENT_SECRET')
        self.refresh_token = get_secret('ZOHO_REFRESH_TOKEN')
        self.auth_url = get_secret('ZOHO_AUTH_URL', 'https://accounts.zoho.in/oauth/v2/token')
        self.api_base_url = get_secret('ZOHO_API_BASE', 'https://www.zohoapis.in/crm/v2')

    def is_configured(self) -> bool:
        """Check if all required Zoho credentials are set."""
        return all([self.client_id, self.client_secret, self.refresh_token])


class ScraperConfig:
    """TenderDetail.com scraper configuration."""

    BASE_URL = "https://www.tenderdetail.com"

    def __init__(self):
        self.username = get_secret('SCRAPER_USERNAME')
        self.password = get_secret('SCRAPER_PASSWORD')
        self.consecutive_existing_limit = 20
        self.max_daily_rows = 5000
        self.warmup_rows = 15
        self.contract_value_min = 30000000  # 3 Cr


class SDRConfig:
    """SDR/BDR assignment configuration."""

    def __init__(self):
        self.preeti_id = get_secret('SDR_PREETI_ID', '977830000000490001')
        self.kanika_id = get_secret('SDR_KANIKA_ID', '977830000004737001')
        self.mayank_id = get_secret('BDR_MAYANK_ID', '977830000005170028')
        self.vinay_id = get_secret('BDR_VINAY_ID', '')

    def get_assignment_for_value(self, value: float, existing_sdr: Optional[str] = None) -> tuple:
        """
        Get SDR/BDR assignment based on value and existing relationship.

        Returns: (sdr_id, bdr_id)
        """
        # Rule 1: Preserve existing SDR relationship
        if existing_sdr:
            # Keep existing SDR, assign corresponding BDR
            if existing_sdr == self.kanika_id:
                return (self.kanika_id, self.mayank_id)
            elif existing_sdr == self.preeti_id:
                return (self.preeti_id, self.vinay_id or self.mayank_id)
            else:
                return (existing_sdr, self.mayank_id)

        # Rule 2: Value-based assignment for new accounts
        if value >= 100000000:  # > 10 Crores
            return (self.kanika_id, self.mayank_id)
        else:  # 3-10 Crores
            return (self.preeti_id, self.vinay_id or self.mayank_id)


class BusinessRules:
    """Business rules for filtering and processing."""

    def __init__(self, db_connection=None):
        # Default values (can be overridden from database)
        self.value_min_l1 = int(get_secret('VALUE_MIN_L1', '30000000'))  # 3 Cr
        self.value_min_participant = int(get_secret('VALUE_MIN_PARTICIPANT', '100000000'))  # 10 Cr
        self.value_max = int(get_secret('VALUE_MAX', '5000000000'))  # 500 Cr
        self.max_winners_exclude = int(get_secret('MAX_WINNERS_EXCLUDE', '2'))

        # Load from database if connection provided
        if db_connection:
            self._load_from_db(db_connection)

    def _load_from_db(self, conn):
        """Load configuration from sync_config table."""
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT config_key, config_value FROM sync_config")
            for row in cursor.fetchall():
                key = row['config_key']
                value = row['config_value']
                if key == 'VALUE_MIN_L1':
                    self.value_min_l1 = int(value)
                elif key == 'VALUE_MIN_PARTICIPANT':
                    self.value_min_participant = int(value)
                elif key == 'VALUE_MAX':
                    self.value_max = int(value)
                elif key == 'MAX_WINNERS_EXCLUDE':
                    self.max_winners_exclude = int(value)
            cursor.close()
        except Exception:
            pass  # Use defaults if table doesn't exist


class EmailConfig:
    """Email notification configuration."""

    def __init__(self):
        self.smtp_email = get_secret('SMTP_EMAIL')
        self.smtp_password = get_secret('SMTP_PASSWORD')
        self.recipients = get_secret('EMAIL_RECIPIENTS', '').split(',')
        self.smtp_host = 'smtp.gmail.com'
        self.smtp_port = 587


class SlackConfig:
    """Slack notification configuration."""

    def __init__(self):
        self.webhook_url = get_secret('SLACK_WEBHOOK_URL')

    def is_configured(self) -> bool:
        return bool(self.webhook_url)


# Singleton instances
db_config = DatabaseConfig()
zoho_config = ZohoConfig()
scraper_config = ScraperConfig()
sdr_config = SDRConfig()
email_config = EmailConfig()
slack_config = SlackConfig()
