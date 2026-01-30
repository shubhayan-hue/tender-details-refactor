"""
SDR/BDR assignment logic for tender sync.

Key Rule: Account relationship > Tender value
If an SDR already owns an account, ALL tasks for that account go to that SDR.
"""

import logging
from typing import Optional, Tuple
from dataclasses import dataclass

from ..core.config import sdr_config

logger = logging.getLogger('tender_sync.sync.assignment')


@dataclass
class Assignment:
    """SDR/BDR assignment result."""
    sdr_id: str
    bdr_id: Optional[str]
    reason: str


class AssignmentManager:
    """
    Manages SDR/BDR assignment based on business rules.

    Assignment Priority:
    1. Existing account SDR relationship (preserves cadence)
    2. Value-based assignment for new accounts:
       - > 10 Cr: Kanika (SDR) / Mayank (BDR)
       - 3-10 Cr: Preeti (SDR) / Vinay (BDR)
    """

    def __init__(self):
        self.config = sdr_config
        self._round_robin_counter = 0

    def get_assignment(
        self,
        tender_value: float,
        existing_sdr: Optional[str] = None,
        existing_bdr: Optional[str] = None
    ) -> Assignment:
        """
        Get SDR/BDR assignment for a tender.

        Args:
            tender_value: Contract value of the tender
            existing_sdr: Existing SDR ID on the account (if any)
            existing_bdr: Existing BDR ID on the account (if any)

        Returns:
            Assignment object with SDR/BDR IDs and reason
        """
        # Rule 1: Preserve existing account relationship
        if existing_sdr:
            # Keep existing SDR, determine corresponding BDR
            if existing_sdr == self.config.kanika_id:
                bdr_id = existing_bdr or self.config.mayank_id
            elif existing_sdr == self.config.preeti_id:
                bdr_id = existing_bdr or self.config.vinay_id or self.config.mayank_id
            else:
                bdr_id = existing_bdr or self.config.mayank_id

            return Assignment(
                sdr_id=existing_sdr,
                bdr_id=bdr_id,
                reason=f"Preserved existing account SDR relationship"
            )

        # Rule 2: Value-based assignment for new accounts
        if tender_value and tender_value >= 100000000:  # > 10 Crores
            return Assignment(
                sdr_id=self.config.kanika_id,
                bdr_id=self.config.mayank_id,
                reason=f"Value-based: >{format_crores(tender_value)} Cr -> Kanika/Mayank"
            )
        else:  # 3-10 Crores
            return Assignment(
                sdr_id=self.config.preeti_id,
                bdr_id=self.config.vinay_id or self.config.mayank_id,
                reason=f"Value-based: {format_crores(tender_value)} Cr -> Preeti/Vinay"
            )

    def get_round_robin_assignment(self) -> Assignment:
        """
        Get assignment using round-robin (for legacy compatibility).

        Returns:
            Assignment object
        """
        sdr_pool = [self.config.preeti_id, self.config.kanika_id]
        sdr_id = sdr_pool[self._round_robin_counter % len(sdr_pool)]
        self._round_robin_counter += 1

        if sdr_id == self.config.kanika_id:
            bdr_id = self.config.mayank_id
        else:
            bdr_id = self.config.vinay_id or self.config.mayank_id

        return Assignment(
            sdr_id=sdr_id,
            bdr_id=bdr_id,
            reason=f"Round-robin assignment #{self._round_robin_counter}"
        )

    def get_participant_assignment(self) -> Assignment:
        """
        Get fixed assignment for participant sync.
        All participants go to Kanika (SDR) / Mayank (BDR).

        Returns:
            Assignment object
        """
        return Assignment(
            sdr_id=self.config.kanika_id,
            bdr_id=self.config.mayank_id,
            reason="Participant sync: Kanika/Mayank"
        )


def format_crores(value: float) -> str:
    """Format value in crores for display."""
    if not value:
        return "0"
    return f"{value / 10000000:.1f}"


# Singleton instance
_manager: Optional[AssignmentManager] = None


def get_assignment_manager() -> AssignmentManager:
    """Get or create the assignment manager instance."""
    global _manager
    if _manager is None:
        _manager = AssignmentManager()
    return _manager
