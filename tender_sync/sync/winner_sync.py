"""
Winner (L1) Sync Service.
Syncs tender winners to Zoho CRM: Account -> Tender -> Task
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field

from ..core.database import get_connection, log_sync_start, log_sync_complete
from ..core.text_utils import clean_name, generate_match_key, format_value_display, format_contract_date, validate_company_name
from ..zoho.client import get_client, AccountInfo
from .filters import TenderFilter, fetch_winners
from .assignment import get_assignment_manager

logger = logging.getLogger('tender_sync.sync.winner')


@dataclass
class SyncResult:
    """Result of a sync operation."""
    status: str = "success"
    synced: int = 0
    failed: int = 0
    skipped: int = 0
    new_accounts: int = 0
    new_tenders: int = 0
    new_tasks: int = 0
    unique_accounts: int = 0
    sdr_distribution: Dict[str, int] = field(default_factory=dict)
    failure_details: List[Dict] = field(default_factory=list)
    error_message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            'status': self.status,
            'synced': self.synced,
            'failed': self.failed,
            'skipped': self.skipped,
            'new_accounts': self.new_accounts,
            'new_tenders': self.new_tenders,
            'new_tasks': self.new_tasks,
            'unique_accounts': self.unique_accounts,
            'sdr_distribution': self.sdr_distribution,
            'failure_details': self.failure_details[:10],  # Limit for JSON output
            'error_message': self.error_message
        }


class WinnerSyncService:
    """
    Service for syncing L1 winners to Zoho CRM.

    Creates the following structure:
    - Account (contractor)
    - Tender (linked to Account)
    - Task (linked to Account, with tender details)
    """

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.zoho = get_client()
        self.filter = TenderFilter()
        self.assignment = get_assignment_manager()
        self.account_cache: Dict[str, dict] = {}

    def run(
        self,
        lookback_days: int = 10,
        specific_dates: List[str] = None
    ) -> SyncResult:
        """
        Run the winner sync process.

        Args:
            lookback_days: Number of days to look back for contract dates
            specific_dates: Specific dates to sync (overrides lookback_days)

        Returns:
            SyncResult object with statistics
        """
        result = SyncResult()
        log_id = log_sync_start('winner_sync')

        try:
            # Determine date range
            if specific_dates:
                dates = specific_dates
            else:
                dates = [
                    (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
                    for i in range(lookback_days)
                ]

            logger.info("=" * 70)
            logger.info("WINNER (L1) SYNC STARTED")
            logger.info("=" * 70)
            logger.info(f"Mode: {'DRY RUN' if self.dry_run else 'LIVE'}")
            logger.info(f"Date Range: {dates[0]} to {dates[-1]}")
            logger.info("=" * 70)

            # Fetch winners from database
            winners = fetch_winners(dates)
            logger.info(f"Found {len(winners)} winners to process")

            if not winners:
                logger.info("No winners to process")
                log_sync_complete(log_id, 0, 0, 0)
                return result

            # Process each winner
            for winner in winners:
                try:
                    self._process_winner(winner, result)
                except Exception as e:
                    logger.error(f"Failed to process winner BRR {winner.get('brr')}: {e}")
                    result.failed += 1
                    result.failure_details.append({
                        'brr': winner.get('brr'),
                        'error': str(e)[:100]
                    })

            result.unique_accounts = len(self.account_cache)

            logger.info("=" * 70)
            logger.info("SYNC COMPLETE")
            logger.info(f"Synced: {result.synced} | Failed: {result.failed} | Skipped: {result.skipped}")
            logger.info(f"New Accounts: {result.new_accounts} | Tenders: {result.new_tenders} | Tasks: {result.new_tasks}")
            logger.info("=" * 70)

            log_sync_complete(log_id, len(winners), result.synced, result.failed)

        except Exception as e:
            logger.error(f"Critical error: {e}")
            result.status = "failed"
            result.error_message = str(e)
            log_sync_complete(log_id, 0, 0, 0, str(e))

        return result

    def _process_winner(self, winner: Dict, result: SyncResult):
        """Process a single winner record."""
        brr = winner.get('brr', 'UNKNOWN')
        raw_name = winner.get('winner_name', '')

        # Validate
        validation_errors = validate_company_name(raw_name)
        if validation_errors:
            logger.warning(f"Skipping BRR {brr}: {', '.join(validation_errors)}")
            result.skipped += 1
            return

        # Apply filter rules
        should_sync, reason = self.filter.filter_winner(winner)
        if not should_sync:
            logger.info(f"Filtered out BRR {brr}: {reason}")
            result.skipped += 1
            return

        # Generate clean name and match key
        name = winner.get('clean_name') or clean_name(raw_name)
        key = winner.get('match_key') or generate_match_key(name)

        logger.info(f"Processing: {name[:40]}... (BRR: {brr})")

        # Check cache first
        if key in self.account_cache:
            cached = self.account_cache[key]
            acc_id = cached['acc_id']
            sdr_id = cached['sdr_id']
            is_new = cached['is_new']
            logger.info(f"  Account (cached): {acc_id}")
        else:
            # Find or create account
            acc_id, sdr_id, is_new = self._ensure_account(name, key, winner.get('contract_value'))

            if not acc_id:
                result.failed += 1
                result.failure_details.append({'brr': brr, 'error': 'Account creation failed'})
                return

            self.account_cache[key] = {'acc_id': acc_id, 'sdr_id': sdr_id, 'is_new': is_new}

            if is_new:
                result.new_accounts += 1

        # Track SDR distribution
        result.sdr_distribution[sdr_id] = result.sdr_distribution.get(sdr_id, 0) + 1

        # Create tender
        tender_name = winner.get('tender_no') or winner.get('tender_id') or str(brr)

        existing_tender = self.zoho.search_tender(tender_name)
        if existing_tender:
            logger.info(f"  Tender exists: {existing_tender}")
        else:
            logger.info(f"  Creating tender...")
            if not self.dry_run:
                tender_id = self.zoho.create_tender(
                    account_id=acc_id,
                    name=tender_name,
                    authority=winner.get('authority', ''),
                    value=winner.get('contract_value'),
                    award_date=winner.get('contract_date'),
                    owner_id=sdr_id
                )
                if tender_id:
                    result.new_tenders += 1
                    logger.info(f"  Tender created: {tender_id}")
            else:
                result.new_tenders += 1

        # Create task
        label = "Not Enriched" if is_new else "Enriched"
        date_str = format_contract_date(winner.get('contract_date'))
        value_str = format_value_display(winner.get('contract_value'))

        subject = f"{str(winner.get('authority', ''))[:30]} | {value_str} | {date_str} | {label}"

        existing_task = self.zoho.search_task(subject)
        if existing_task:
            logger.info(f"  Task exists")
        else:
            logger.info(f"  Creating task...")
            if not self.dry_run:
                description = f"BRR: {brr}\nContractor: {name}"
                task_id = self.zoho.create_task(
                    account_id=acc_id,
                    subject=subject,
                    description=description,
                    owner_id=sdr_id,
                    priority="High" if is_new else "Normal"
                )
                if task_id:
                    result.new_tasks += 1
            else:
                result.new_tasks += 1

        result.synced += 1

    def _ensure_account(self, name: str, key: str, value: float) -> tuple:
        """
        Find or create an account.

        Returns:
            Tuple of (account_id, sdr_id, is_new)
        """
        # Try to find existing account
        account = self.zoho.find_account(key, name)

        if account:
            # Get assignment based on existing SDR
            assignment = self.assignment.get_assignment(
                tender_value=value,
                existing_sdr=account.sdr_assigned,
                existing_bdr=account.bdr_assigned
            )

            # Update SDR if not assigned
            if not account.sdr_assigned and not self.dry_run:
                self.zoho.update_account_sdr(account.id, assignment.sdr_id, assignment.bdr_id)

            logger.info(f"  Account exists: {account.id} | SDR: {assignment.sdr_id[-6:]}")
            return account.id, assignment.sdr_id, False

        # Create new account
        assignment = self.assignment.get_assignment(tender_value=value)
        logger.info(f"  Creating account | {assignment.reason}")

        if not self.dry_run:
            acc_id = self.zoho.create_account(name, key, assignment.sdr_id, assignment.bdr_id)
            if not acc_id:
                raise Exception("Account creation failed")
            logger.info(f"  Account created: {acc_id}")
            return acc_id, assignment.sdr_id, True

        return f"DRY_ACC_{len(self.account_cache)}", assignment.sdr_id, True
