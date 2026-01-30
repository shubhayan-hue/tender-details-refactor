#!/usr/bin/env python3
"""
CLI script for scraping tenders from TenderDetail.com.

Usage:
    python scripts/scrape_tenders.py [--max-rows 5000] [--output-format json]

Exit Codes:
    0 - Success
    1 - Authentication failed
    2 - Partial failure (some records failed)
    3 - Complete failure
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
