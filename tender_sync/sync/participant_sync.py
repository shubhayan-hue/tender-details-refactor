"""
Participant Sync Service.
Syncs tender participants (non-winners) to Zoho CRM.
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass, field

from ..core.database import get_connection, log_sync_start, log_sync_complete, get_excluded_beneficiaries
from ..core.text_utils import clean_name, generate_match_key, format_value_display, format_contract_date, validate_company_name
from ..core.config import BusinessRules
from ..zoho.client import get_client
from .filters import TenderFilter, fetch_participants
from .assignment import get_assignment_manager

logger = logging.getLogger('tender_sync.sync.participant')


@dataclass
class SyncResult:
    """Result of a sync operation."""
    status: str = "success"
    total: int = 0
    synced: int = 0
    failed: int = 0
    skipped: int = 0
    new_accounts: int = 0
    new_tenders: int = 0
    new_tasks: int = 0
    error_message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            'status': self.status,
            'total': self.total,
            'synced': self.synced,
            'failed': self.failed,
            'skipped': self.skipped,
            'new_accounts': self.new_accounts,
            'new_tenders': self.new_tenders,
            'new_tasks': self.new_tasks,
            'error_message': self.error_message
        }


class ParticipantSyncService:
    """
    Service for syncing tender participants to Zoho CRM.

    Filters:
    - Tender value >= 10 Crores
    - Non-winners only (is_awarded = 0)
    - Excludes IOCL, GAIL, PWD

    Assignment:
    - All participants go to Kanika (SDR) / Mayank (BDR)
    """

    def __init__(self, dry_run: bool = False, require_enrichment: bool = True, create_tasks: bool = True):
        self.dry_run = dry_run
        self.require_enrichment = require_enrichment
        self.create_tasks = create_tasks
        self.zoho = get_client()
        self.filter = TenderFilter()
        self.assignment = get_assignment_manager()
        self.rules = BusinessRules()

    def run(
        self,
        lookback_days: int = 3,
        specific_dates: List[str] = None
    ) -> SyncResult:
        """
        Run the participant sync process.

        Args:
            lookback_days: Number of days to look back
            specific_dates: Specific dates to sync

        Returns:
            SyncResult object
        """
        result = SyncResult()
        log_id = log_sync_start('participant_sync')

        try:
            # Determine date range
            if specific_dates:
                dates = specific_dates
            else:
                dates = [
                    (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
                    for i in range(lookback_days + 1)
                ]

            logger.info("=" * 70)
            logger.info("PARTICIPANT SYNC STARTED")
            logger.info("=" * 70)
            logger.info(f"Mode: {'DRY RUN' if self.dry_run else 'LIVE'}")
            logger.info(f"Require Enrichment: {self.require_enrichment}")
            logger.info(f"Create Tasks: {self.create_tasks}")
            logger.info(f"Min Value: {format_value_display(self.rules.value_min_participant)}")
            logger.info(f"Date Range: {dates[-1]} to {dates[0]}")
            logger.info("=" * 70)

            # Get excluded beneficiaries
            excluded = get_excluded_beneficiaries()
            logger.info(f"Excluded beneficiaries: {len(excluded)}")

            # Fetch participants
            participants = fetch_participants(dates, self.rules.value_min_participant, excluded)
            logger.info(f"Found {len(participants)} participants to process")

            result.total = len(participants)

            if not participants:
                logger.info("No participants to process")
                log_sync_complete(log_id, 0, 0, 0)
                return result

            # Process each participant
            for participant in participants:
                try:
                    self._process_participant(participant, result)
                except Exception as e:
                    brr = participant.get('brr', 'UNKNOWN')
                    logger.error(f"Failed to process participant BRR {brr}: {e}")
                    result.failed += 1

            logger.info("=" * 70)
            logger.info("SYNC COMPLETE")
            logger.info(f"Total: {result.total} | Synced: {result.synced}")
            logger.info(f"New Accounts: {result.new_accounts} | Tenders: {result.new_tenders} | Tasks: {result.new_tasks}")
            logger.info(f"Skipped: {result.skipped} | Failed: {result.failed}")
            logger.info("=" * 70)

            log_sync_complete(log_id, result.total, result.synced, result.failed)

        except Exception as e:
            logger.error(f"Critical error: {e}")
            result.status = "failed"
            result.error_message = str(e)
            log_sync_complete(log_id, 0, 0, 0, str(e))

        return result

    def _process_participant(self, participant: Dict, result: SyncResult):
        """Process a single participant record."""
        brr = participant.get('brr', 'UNKNOWN')
        raw_name = participant.get('participant_name', '')

        # Validate name
        validation_errors = validate_company_name(raw_name)
        if validation_errors:
            logger.warning(f"Skipping BRR {brr}: {', '.join(validation_errors)}")
            result.skipped += 1
            return

        # Generate clean name and match key
        name = participant.get('clean_name') or clean_name(raw_name)
        key = participant.get('match_key') or generate_match_key(name)

        logger.info(f"Processing: {name[:30]}... | BRR: {brr}")

        # Get participant assignment (fixed: Kanika/Mayank)
        assignment = self.assignment.get_participant_assignment()

        # Find or create account
        account = self.zoho.find_account(key, name)

        if account:
            # Check enrichment requirement
            if self.require_enrichment:
                has_contact = self.zoho.has_contact_details(account)
                if not has_contact:
                    logger.info(f"  Skipping: Account not enriched (no contact details)")
                    result.skipped += 1
                    return

            logger.info(f"  Account exists: {account.id}")
            acc_id = account.id

            # Update assignments if needed
            if not self.dry_run:
                self.zoho.update_account_sdr(acc_id, assignment.sdr_id, assignment.bdr_id)

        else:
            # Skip new accounts if enrichment required
            if self.require_enrichment:
                logger.info(f"  Skipping: New account (enrichment required)")
                result.skipped += 1
                return

            # Create new account
            logger.info(f"  Creating account (SDR: Kanika, BDR: Mayank)")
            if not self.dry_run:
                acc_id = self.zoho.create_account(name, key, assignment.sdr_id, assignment.bdr_id)
                if not acc_id:
                    raise Exception("Account creation failed")
                logger.info(f"  Account created: {acc_id}")
                result.new_accounts += 1
            else:
                acc_id = f"DRY_ACC_{result.new_accounts}"
                result.new_accounts += 1

        # Create tender
        tender_name = participant.get('tender_no') or str(brr)
        brief = participant.get('tender_brief_detail') or participant.get('tender_brief') or ""

        existing_tender = self.zoho.search_tender(tender_name, acc_id)
        if existing_tender:
            logger.info(f"  Tender exists: {existing_tender}")
            tender_id = existing_tender
        else:
            logger.info(f"  Creating tender...")
            if not self.dry_run:
                tender_id = self.zoho.create_tender(
                    account_id=acc_id,
                    name=tender_name,
                    authority=participant.get('authority', ''),
                    value=participant.get('contract_value'),
                    award_date=participant.get('contract_date'),
                    owner_id=assignment.bdr_id,  # BDR owns participant tenders
                    status="Participant",
                    description=brief[:500]
                )
                if tender_id:
                    result.new_tenders += 1
                    logger.info(f"  Tender created: {tender_id}")

                    # Add note with tender details
                    if brief:
                        self.zoho.create_note(tender_id, "Tenders", brief)
            else:
                result.new_tenders += 1

        # Create task
        if self.create_tasks:
            value_str = format_value_display(participant.get('contract_value'))
            date_str = str(participant.get('contract_date') or '')
            authority = str(participant.get('authority', ''))[:25]

            subject = f"{authority} | {value_str} | {date_str} | {name[:20]}"

            existing_task = self.zoho.search_task(subject, acc_id)
            if existing_task:
                logger.info(f"  Task exists")
            else:
                logger.info(f"  Creating task for Kanika...")
                if not self.dry_run:
                    task_id = self.zoho.create_task(
                        account_id=acc_id,
                        subject=subject,
                        description=brief[:2000],
                        owner_id=assignment.sdr_id,
                        status="Participant",
                        value_display=value_str,
                        beneficiary=participant.get('authority', '')
                    )
                    if task_id:
                        result.new_tasks += 1
                else:
                    result.new_tasks += 1
        else:
            logger.info(f"  Task creation disabled")

        result.synced += 1
