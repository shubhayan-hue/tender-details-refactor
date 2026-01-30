"""
Filtering logic for tender sync.
Applies business rules to determine which tenders should be synced.
"""

import logging
from typing import Dict, List, Optional, Tuple
from datetime import date

from ..core.database import get_excluded_beneficiaries, get_cursor
from ..core.config import BusinessRules

logger = logging.getLogger('tender_sync.sync.filters')


class TenderFilter:
    """
    Filter for determining which tenders should be synced.

    Business Rules:
    - L1 Winners: Value > 3 Cr and < 500 Cr
    - Participants: Value > 10 Cr and < 500 Cr
    - Exclude: IOCL, GAIL, PWD (from excluded_beneficiaries table)
    - Exclude: Tenders with >= 2 winners
    - Contract Date: If NULL, set to current date
    """

    def __init__(self, db_connection=None):
        self.rules = BusinessRules(db_connection)
        self._excluded_beneficiaries = None

    @property
    def excluded_beneficiaries(self) -> List[str]:
        """Lazy-load excluded beneficiaries from database."""
        if self._excluded_beneficiaries is None:
            self._excluded_beneficiaries = get_excluded_beneficiaries()
            logger.info(f"Loaded {len(self._excluded_beneficiaries)} excluded beneficiaries")
        return self._excluded_beneficiaries

    def is_valid_value_for_l1(self, value: float) -> bool:
        """Check if value is within L1 sync range."""
        if value is None:
            return False
        return self.rules.value_min_l1 < value < self.rules.value_max

    def is_valid_value_for_participant(self, value: float) -> bool:
        """Check if value is within participant sync range."""
        if value is None:
            return False
        return self.rules.value_min_participant < value < self.rules.value_max

    def is_excluded_beneficiary(self, authority: str) -> bool:
        """Check if the beneficiary is in the exclusion list."""
        if not authority:
            return False

        authority_lower = authority.lower()
        for excluded in self.excluded_beneficiaries:
            if excluded.lower() in authority_lower or authority_lower in excluded.lower():
                return True
        return False

    def get_winner_count(self, brr: int) -> int:
        """Get the number of awarded participants for a tender."""
        with get_cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*) as count
                FROM tender_participants
                WHERE tender_brr = %s AND is_awarded = 1
            """, (brr,))
            result = cursor.fetchone()
            return result['count'] if result else 0

    def should_exclude_by_winner_count(self, brr: int) -> bool:
        """Check if tender should be excluded due to too many winners."""
        count = self.get_winner_count(brr)
        return count >= self.rules.max_winners_exclude

    def normalize_contract_date(self, contract_date) -> date:
        """
        Normalize contract date, using today if NULL.

        Args:
            contract_date: Date or None

        Returns:
            date object
        """
        if contract_date is None:
            return date.today()
        return contract_date

    def filter_winner(self, winner: Dict) -> Tuple[bool, str]:
        """
        Check if a winner should be synced.

        Args:
            winner: Dict with winner data (brr, authority, contract_value)

        Returns:
            Tuple of (should_sync: bool, reason: str)
        """
        brr = winner.get('brr')
        authority = winner.get('authority', '')
        value = winner.get('contract_value')

        # Check value range
        if not self.is_valid_value_for_l1(value):
            return False, f"Value {value} outside L1 range (3-500 Cr)"

        # Check excluded beneficiary
        if self.is_excluded_beneficiary(authority):
            return False, f"Beneficiary '{authority}' is excluded"

        # Check winner count
        if self.should_exclude_by_winner_count(brr):
            return False, f"Tender has {self.rules.max_winners_exclude}+ winners"

        return True, "OK"

    def filter_participant(self, participant: Dict) -> Tuple[bool, str]:
        """
        Check if a participant should be synced.

        Args:
            participant: Dict with participant data

        Returns:
            Tuple of (should_sync: bool, reason: str)
        """
        authority = participant.get('authority', '')
        value = participant.get('contract_value')

        # Check value range (higher threshold for participants)
        if not self.is_valid_value_for_participant(value):
            return False, f"Value {value} outside participant range (10-500 Cr)"

        # Check excluded beneficiary
        if self.is_excluded_beneficiary(authority):
            return False, f"Beneficiary '{authority}' is excluded"

        return True, "OK"


def fetch_winners(dates: List[str]) -> List[Dict]:
    """
    Fetch all winners for given contract dates.

    Args:
        dates: List of date strings (YYYY-MM-DD format)

    Returns:
        List of winner dictionaries
    """
    with get_cursor() as cursor:
        placeholders = ','.join(['%s'] * len(dates))
        cursor.execute(f"""
            SELECT
                t.brr,
                t.tender_no,
                t.tender_id,
                t.authority,
                t.tender_brief,
                t.contract_value,
                t.contract_date,
                tp.id as participant_id,
                tp.name as winner_name,
                tp.clean_name,
                tp.match_key
            FROM tenders t
            JOIN tender_participants tp ON t.brr = tp.tender_brr
            WHERE t.contract_date IN ({placeholders})
              AND tp.is_awarded = 1
            ORDER BY t.contract_date DESC, t.brr
        """, dates)

        return cursor.fetchall()


def fetch_participants(dates: List[str], min_value: float, excluded_beneficiaries: List[str]) -> List[Dict]:
    """
    Fetch all participants for given contract dates.

    Args:
        dates: List of date strings (YYYY-MM-DD format)
        min_value: Minimum contract value
        excluded_beneficiaries: List of beneficiaries to exclude

    Returns:
        List of participant dictionaries
    """
    with get_cursor() as cursor:
        date_placeholders = ','.join(['%s'] * len(dates))
        beneficiary_placeholders = ','.join(['%s'] * len(excluded_beneficiaries))

        query = f"""
            SELECT
                t.brr,
                t.tender_id as tender_no,
                t.authority,
                t.tender_brief,
                t.contract_value,
                t.contract_date,
                td.work_detail as tender_brief_detail,
                tp.id as participant_id,
                tp.name as participant_name,
                tp.clean_name,
                tp.match_key,
                tp.is_awarded
            FROM tenders t
            JOIN tender_participants tp ON t.brr = tp.tender_brr
            LEFT JOIN tender_details td ON t.brr = td.tender_brr
            WHERE t.contract_value >= %s
              AND t.contract_date IN ({date_placeholders})
              AND tp.is_awarded = 0
        """

        params = [min_value] + dates

        if excluded_beneficiaries:
            query += f" AND t.authority NOT IN ({beneficiary_placeholders})"
            params.extend(excluded_beneficiaries)

        query += " ORDER BY t.contract_date DESC, t.brr"

        cursor.execute(query, params)
        return cursor.fetchall()
