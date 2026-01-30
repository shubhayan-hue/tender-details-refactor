#!/usr/bin/env python3
"""
CLI script for syncing tender participants to Zoho CRM.

Usage:
    python scripts/sync_participants.py [--lookback-days 3] [--dry-run] [--output-format json]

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

from tender_sync.sync.participant_sync import ParticipantSyncService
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
    parser = argparse.ArgumentParser(description='Sync tender participants to Zoho CRM')
    parser.add_argument('--lookback-days', type=int, default=3, help='Number of days to look back')
    parser.add_argument('--dates', nargs='+', help='Specific dates to sync (YYYY-MM-DD)')
    parser.add_argument('--dry-run', action='store_true', help='Preview without making changes')
    parser.add_argument('--no-tasks', action='store_true', help='Skip task creation')
    parser.add_argument('--include-new-accounts', action='store_true', help='Create new accounts (default: only enriched)')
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
        service = ParticipantSyncService(
            dry_run=args.dry_run,
            require_enrichment=not args.include_new_accounts,
            create_tasks=not args.no_tasks
        )

        result = service.run(
            lookback_days=args.lookback_days,
            specific_dates=args.dates
        )

        # Output result
        if args.output_format == 'json':
            print(json.dumps(result.to_dict(), indent=2))
        else:
            print(f"\n{'='*50}")
            print("PARTICIPANT SYNC COMPLETE")
            print(f"{'='*50}")
            print(f"Status: {result.status}")
            print(f"Mode: {'DRY RUN' if args.dry_run else 'LIVE'}")
            print(f"Total Processed: {result.total}")
            print(f"Synced: {result.synced}")
            print(f"Failed: {result.failed}")
            print(f"Skipped: {result.skipped}")
            print(f"New Accounts: {result.new_accounts}")
            print(f"New Tenders: {result.new_tenders}")
            print(f"New Tasks: {result.new_tasks}")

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
