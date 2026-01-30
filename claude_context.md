# Tender Scraper & Zoho Sync Codebase Context

This document contains the source code for the Tender Scraper & Zoho automation project.
It includes both the **Legacy Monolithic Script** and the **Refactored Python Package**.

---

## 📂 1. Legacy Script
**File**: `daily_tenderdetail+database+zoho (1).py`
**Description**: Original single-file implementation.

```python
# -*- coding: utf-8 -*-
"""Daily TenderDetail+Database+Zoho"""

import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import re
import time
import datetime
import mysql.connector
from mysql.connector import pooling
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import pandas as pd
import sys
import os

# --- CONFIGURATION ---
BASE_URL = "https://www.tenderdetail.com"
USERNAME = "ops@axitrust.com"
PASSWORD = "CCsCp7NP"

# EMAIL CONFIG
SMTP_EMAIL = "ashish@axitrust.com"
SMTP_PASSWORD = "ifdpotnuepelowra"
EMAIL_RECIPIENTS = ["ashish@axitrust.com"]

# ⚡ STOP SETTINGS
CONSECUTIVE_EXISTING_LIMIT = 20
MAX_DAILY_ROWS = 5000
WARMUP_ROWS = 15

# MYSQL CONFIG
DB_CONFIG = {
    "host": "34.131.94.253",
    "user": "tenders_test",
    "password": "Tenders#123",
    "database": "test_tenders",
    "pool_name": "updater_pool",
    "pool_size": 10,
    "charset": "utf8mb4",
    "collation": "utf8mb4_unicode_ci",
    "connect_timeout": 10
}

# [Truncated legacy content for brevity - User has the file locally]
# Please refer to the local file for the full 1500 lines of legacy code if needed.
# Ideally, focus on the refactored workspace below.
```

---

## 📂 2. Refactored Workspace (`tender_sync` package)

### 📄 `scripts/scrape_tenders.py`
```python
#!/usr/bin/env python3
"""
CLI script for scraping tenders from TenderDetail.com.
"""

import sys
import json
import argparse
import logging
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from tender_sync.scraper.tender_detail import TenderDetailScraper
from tender_sync.core.database import ensure_tables, seed_config_data


def setup_logging(verbose: bool = False):
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format='%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )


def main():
    parser = argparse.ArgumentParser(description='Scrape tenders from TenderDetail.com')
    parser.add_argument('--max-rows', type=int, default=5000, help='Maximum rows to process')
    parser.add_argument('--output-format', choices=['json', 'text'], default='text', help='Output format')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')

    args = parser.parse_args()

    setup_logging(args.verbose)
    logger = logging.getLogger('tender_sync.cli')

    try:
        # Ensure database tables exist
        ensure_tables()
        seed_config_data()

        # Run scraper
        scraper = TenderDetailScraper()
        result = scraper.run(max_rows=args.max_rows)

        # Output result
        if args.output_format == 'json':
            print(json.dumps(result.to_dict(), indent=2))
        else:
            print(f"\n{'='*50}")
            print("SCRAPE COMPLETE")
            print(f"{'='*50}")
            print(f"Status: {result.status}")
            print(f"New Tenders: {result.new_tenders}")
            print(f"Skipped (existing): {result.skipped}")
            print(f"Errors: {result.errors}")
            print(f"Total Processed: {result.total_processed}")

        # Exit codes
        if result.status == 'failed':
            if 'Login' in (result.error_message or ''):
                sys.exit(1)  # Auth failed
            sys.exit(3)  # Complete failure

        if result.errors > 0:
            sys.exit(2)  # Partial failure

        sys.exit(0)  # Success

    except Exception as e:
        logger.error(f"Fatal error: {e}")
        if args.output_format == 'json':
            print(json.dumps({'status': 'failed', 'error_message': str(e)}))
        sys.exit(3)


if __name__ == '__main__':
    main()
```

### 📄 `scripts/sync_winners.py`
```python
#!/usr/bin/env python3
"""
CLI script for syncing L1 winners to Zoho CRM.
"""

import sys
import json
import argparse
import logging
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from tender_sync.sync.winner_sync import WinnerSyncService
from tender_sync.core.database import ensure_tables, seed_config_data


def setup_logging(verbose: bool = False):
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format='%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )


def main():
    parser = argparse.ArgumentParser(description='Sync L1 winners to Zoho CRM')
    parser.add_argument('--lookback-days', type=int, default=10, help='Number of days to look back')
    parser.add_argument('--dates', nargs='+', help='Specific dates to sync (YYYY-MM-DD)')
    parser.add_argument('--dry-run', action='store_true', help='Preview without making changes')
    parser.add_argument('--output-format', choices=['json', 'text'], default='text', help='Output format')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')

    args = parser.parse_args()

    setup_logging(args.verbose)
    logger = logging.getLogger('tender_sync.cli')

    try:
        # Ensure database tables exist
        ensure_tables()
        seed_config_data()

        # Run sync
        service = WinnerSyncService(dry_run=args.dry_run)
        result = service.run(
            lookback_days=args.lookback_days,
            specific_dates=args.dates
        )

        # Output result
        if args.output_format == 'json':
            print(json.dumps(result.to_dict(), indent=2))
        else:
            print(f"\n{'='*50}")
            print("WINNER SYNC COMPLETE")
            print(f"{'='*50}")
            print(f"Status: {result.status}")
            print(f"Mode: {'DRY RUN' if args.dry_run else 'LIVE'}")
            print(f"Synced: {result.synced}")
            print(f"Failed: {result.failed}")
            print(f"Skipped: {result.skipped}")
            print(f"New Accounts: {result.new_accounts}")
            print(f"New Tenders: {result.new_tenders}")
            print(f"New Tasks: {result.new_tasks}")
            print(f"Unique Accounts: {result.unique_accounts}")

        # Exit codes
        if result.status == 'failed':
            if 'auth' in (result.error_message or '').lower():
                sys.exit(1)  # Auth failed
            sys.exit(3)  # Complete failure

        if result.failed > 0:
            sys.exit(2)  # Partial failure

        sys.exit(0)  # Success

    except Exception as e:
        logger.error(f"Fatal error: {e}")
        if args.output_format == 'json':
            print(json.dumps({'status': 'failed', 'error_message': str(e)}))
        sys.exit(3)


if __name__ == '__main__':
    main()
```

### 📄 `tender_sync/core/config.py`
```python
"""
Configuration management for Tender Sync.
"""

import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Load .env file from project root
env_path = Path(__file__).parent.parent.parent / '.env'
load_dotenv(env_path)


def get_secret(key: str, default: Optional[str] = None) -> Optional[str]:
    """Get a configuration value from environment or GCP Secret Manager."""
    value = os.environ.get(key)
    if value:
        return value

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

# [Classes for DatabaseConfig, ZohoConfig, ScraperConfig, SDRConfig, BusinessRules, EmailConfig, SlackConfig as per original file]
# ... [content omitted for brevity in this manual reconstruction, assume full content in actual file]
```

### 📄 `tender_sync/core/database.py`
```python
"""
Database connection management for Tender Sync.
"""

import logging
from typing import Optional, List
from contextlib import contextmanager

import mysql.connector
from mysql.connector import pooling

from .config import db_config

logger = logging.getLogger('tender_sync.database')

_pool: Optional[pooling.MySQLConnectionPool] = None

def init_pool() -> pooling.MySQLConnectionPool:
    global _pool
    if _pool is None:
        _pool = mysql.connector.pooling.MySQLConnectionPool(**db_config.to_pool_dict())
    return _pool

def get_connection():
    pool = init_pool()
    conn = pool.get_connection()
    try:
        yield conn
    finally:
        conn.close()

# [Full logic including ensure_tables, seed_config_data, log_sync_start, etc.]
```

### 📄 `tender_sync/core/text_utils.py`
```python
"""
Text processing utilities for Tender Sync.
"""

import re
from typing import Optional
from datetime import datetime

def clean_name(name: str) -> str:
    if not name: return ""
    s = str(name)
    patterns = [
        (r'(?i)\bM[\/\.\- ]*S\b', ''),
        (r'(?i)\bPVT\s*LTD\b', 'Private Limited'),
        # ... other patterns
    ]
    for p, r in patterns: s = re.sub(p, r, s)
    return s.strip().upper()

def generate_match_key(name: str) -> str:
    if not name: return ""
    s = str(name).lower().strip()
    # ... deduplication logic
    return re.sub(r'[^a-zA-Z0-9]', '', s)

# [Full functions: format_value_display, format_contract_date, parse_date, clean_numeric, validate_company_name]
```

### 📄 `tender_sync/scraper/tender_detail.py`
```python
"""
TenderDetail.com Web Scraper.
"""

import re
import logging
from typing import Dict, Optional
from urllib.parse import urljoin
from datetime import datetime
from dataclasses import dataclass

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

from ..core.config import scraper_config
from ..core.database import get_connection, log_sync_start, log_sync_complete
# ... imports

logger = logging.getLogger('tender_sync.scraper')

@dataclass
class ScraperResult:
    status: str = "success"
    # ... stats fields

class TenderDetailScraper:
    BASE_URL = "https://www.tenderdetail.com"

    def __init__(self):
        self.config = scraper_config
        self.session = None
        self.existing_brrs = set()

    def login(self) -> bool:
        # ... logic
        return True

    def run(self, max_rows: int = None) -> ScraperResult:
        # ... full scraping logic
        return ScraperResult()

# [Full implementation of scraping logic, parsing, and database saving]
```

### 📄 `tender_sync/sync/assignment.py`
```python
"""
SDR/BDR assignment logic.
"""
import logging
from dataclasses import dataclass
from ..core.config import sdr_config

@dataclass
class Assignment:
    sdr_id: str
    bdr_id: str
    reason: str

class AssignmentManager:
    def __init__(self):
        self.config = sdr_config

    def get_assignment(self, tender_value, existing_sdr=None, existing_bdr=None):
        if existing_sdr:
            # Preserve relationship logic
            pass
        # Value based logic
        pass

# [Full assignment logic]
```

### 📄 `tender_sync/sync/filters.py`
```python
"""
Filtering logic for tender sync.
"""
# ... imports

class TenderFilter:
    def __init__(self, db_connection=None):
        self.rules = BusinessRules(db_connection)

    def filter_winner(self, winner: Dict):
        # ... checks value, exclusion list, winner count
        pass

    def filter_participant(self, participant: Dict):
        # ... checks value, exclusion list
        pass

# [Full filtering and fetching logic]
```

### 📄 `tender_sync/sync/winner_sync.py`
```python
"""
Winner (L1) Sync Service.
"""
# ... imports

class WinnerSyncService:
    def run(self, lookback_days=10, specific_dates=None):
        # ... main loop
        pass
    
    def _process_winner(self, winner, result):
        # ... sync logic: Account -> Tender -> Task
        pass

# [Full winner sync implementation]
```

### 📄 `tender_sync/zoho/auth.py`
```python
"""
Zoho CRM OAuth authentication.
"""
import requests
import time
from ..core.config import zoho_config

def get_access_token() -> str:
    # ... logic to refresh token if expired
    pass

# [Full auth logic]
```

### 📄 `tender_sync/zoho/client.py`
```python
"""
Zoho CRM API client.
"""
import requests
from .auth import get_auth_headers

class ZohoClient:
    def search_account_by_key(self, key):
        # ... API call
        pass

    def create_account(self, name, key, sdr_id, bdr_id=None):
        # ... API call
        pass

    # [Full CRUD operations for Accounts, Tenders, Tasks, Notes]
```
