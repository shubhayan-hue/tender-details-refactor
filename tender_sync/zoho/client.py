"""
Zoho CRM API client.
Handles all CRUD operations for Accounts, Tenders, Tasks, and Notes.
"""

import logging
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass

import requests

from ..core.config import zoho_config
from .auth import get_auth_headers, retry_with_backoff, invalidate_token

logger = logging.getLogger('tender_sync.zoho.client')


@dataclass
class AccountInfo:
    """Information about a Zoho Account."""
    id: str
    owner_id: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    sdr_assigned: Optional[str] = None
    bdr_assigned: Optional[str] = None


class ZohoClient:
    """Client for Zoho CRM API operations."""

    def __init__(self):
        self.base_url = zoho_config.api_base_url

    def _make_request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        """Make an authenticated request to Zoho API."""
        url = f"{self.base_url}/{endpoint}"
        headers = get_auth_headers()

        # Merge any additional headers
        if 'headers' in kwargs:
            headers.update(kwargs.pop('headers'))

        response = requests.request(method, url, headers=headers, timeout=30, **kwargs)

        # Handle token expiry
        if response.status_code == 401:
            logger.warning("Token expired, refreshing...")
            invalidate_token()
            headers = get_auth_headers()
            response = requests.request(method, url, headers=headers, timeout=30, **kwargs)

        return response

    # =========================================================================
    # Account Operations
    # =========================================================================

    @retry_with_backoff()
    def search_account_by_key(self, key: str) -> Optional[AccountInfo]:
        """
        Search for an account by unique key.

        Args:
            key: Account_Name_Unique_Key value

        Returns:
            AccountInfo if found, None otherwise
        """
        response = self._make_request(
            'GET',
            'Accounts/search',
            params={'criteria': f'(Account_Name_Unique_Key:equals:{key})'}
        )

        if response.status_code == 200:
            data = response.json()
            if data.get('data'):
                acc = data['data'][0]
                sdr = acc.get('SDR_Assigned')
                sdr_id = sdr.get('id') if isinstance(sdr, dict) else sdr
                bdr = acc.get('BDR_Assigned')
                bdr_id = bdr.get('id') if isinstance(bdr, dict) else bdr

                return AccountInfo(
                    id=acc['id'],
                    owner_id=acc.get('Owner', {}).get('id'),
                    phone=acc.get('Phone'),
                    email=acc.get('Company_Email_Address'),
                    sdr_assigned=sdr_id,
                    bdr_assigned=bdr_id
                )
        return None

    @retry_with_backoff()
    def search_account_by_name(self, name: str) -> Optional[AccountInfo]:
        """
        Search for an account by name.

        Args:
            name: Account_Name value

        Returns:
            AccountInfo if found, None otherwise
        """
        response = self._make_request(
            'GET',
            'Accounts/search',
            params={'criteria': f'(Account_Name:equals:{name})'}
        )

        if response.status_code == 200:
            data = response.json()
            if data.get('data'):
                acc = data['data'][0]
                sdr = acc.get('SDR_Assigned')
                sdr_id = sdr.get('id') if isinstance(sdr, dict) else sdr
                bdr = acc.get('BDR_Assigned')
                bdr_id = bdr.get('id') if isinstance(bdr, dict) else bdr

                return AccountInfo(
                    id=acc['id'],
                    owner_id=acc.get('Owner', {}).get('id'),
                    phone=acc.get('Phone'),
                    email=acc.get('Company_Email_Address'),
                    sdr_assigned=sdr_id,
                    bdr_assigned=bdr_id
                )
        return None

    def find_account(self, key: str, name: str) -> Optional[AccountInfo]:
        """
        Find an account by key first, then by name.

        Args:
            key: Match key to search
            name: Clean name to search as fallback

        Returns:
            AccountInfo if found, None otherwise
        """
        # Try by key first
        account = self.search_account_by_key(key)
        if account:
            return account

        # Fallback to name search
        return self.search_account_by_name(name)

    @retry_with_backoff()
    def create_account(
        self,
        name: str,
        key: str,
        sdr_id: str,
        bdr_id: Optional[str] = None
    ) -> Optional[str]:
        """
        Create a new account in Zoho.

        Args:
            name: Account name
            key: Unique key for deduplication
            sdr_id: SDR user ID (also set as owner)
            bdr_id: BDR user ID (optional)

        Returns:
            Account ID if created, None otherwise
        """
        payload = {
            "data": [{
                "Account_Name": name,
                "Account_Name_Unique_Key": key,
                "Owner": {"id": sdr_id},
                "SDR_Assigned": sdr_id
            }]
        }

        if bdr_id:
            payload["data"][0]["BDR_Assigned"] = bdr_id

        response = self._make_request('POST', 'Accounts', json=payload)

        if response.status_code in [200, 201]:
            data = response.json()
            if data.get('data') and data['data'][0].get('status') == 'success':
                account_id = data['data'][0]['details']['id']
                logger.info(f"Created account: {account_id}")
                return account_id

        logger.error(f"Failed to create account: {response.text[:200]}")
        return None

    @retry_with_backoff()
    def update_account_sdr(self, account_id: str, sdr_id: str, bdr_id: Optional[str] = None) -> bool:
        """
        Update SDR/BDR assignment on an account.

        Args:
            account_id: Zoho account ID
            sdr_id: SDR user ID
            bdr_id: BDR user ID (optional)

        Returns:
            True if successful
        """
        payload = {
            "data": [{
                "id": account_id,
                "SDR_Assigned": sdr_id
            }]
        }

        if bdr_id:
            payload["data"][0]["BDR_Assigned"] = bdr_id

        response = self._make_request('PUT', 'Accounts', json=payload)
        success = response.status_code in [200, 201]

        if success:
            logger.info(f"Updated account {account_id} SDR assignment")
        else:
            logger.error(f"Failed to update account SDR: {response.text[:200]}")

        return success

    @retry_with_backoff()
    def check_linked_contacts(self, account_id: str) -> bool:
        """
        Check if an account has linked contacts with phone/email.

        Args:
            account_id: Zoho account ID

        Returns:
            True if contacts with contact details exist
        """
        response = self._make_request(
            'GET',
            'Contacts/search',
            params={'criteria': f'(Account_Name:equals:{account_id})'}
        )

        if response.status_code == 200:
            data = response.json()
            if data.get('data'):
                for contact in data['data']:
                    phone = contact.get('Phone') or contact.get('Mobile') or contact.get('Other_Phone')
                    email = contact.get('Email') or contact.get('Secondary_Email')
                    if (phone and phone.strip()) or (email and email.strip()):
                        return True
        return False

    def has_contact_details(self, account: AccountInfo) -> bool:
        """
        Check if an account has contact details.

        Args:
            account: AccountInfo object

        Returns:
            True if phone or email is available
        """
        if (account.phone and account.phone.strip()) or (account.email and account.email.strip()):
            return True

        # Check linked contacts as fallback
        return self.check_linked_contacts(account.id)

    # =========================================================================
    # Tender Operations
    # =========================================================================

    @retry_with_backoff()
    def search_tender(self, name: str, account_id: Optional[str] = None) -> Optional[str]:
        """
        Search for a tender by name (and optionally account).

        Args:
            name: Tender name
            account_id: Account ID to filter by

        Returns:
            Tender ID if found, None otherwise
        """
        if account_id:
            criteria = f"((Name:equals:{name})and(Contractor:equals:{account_id}))"
        else:
            criteria = f"(Name:equals:{name})"

        response = self._make_request(
            'GET',
            'Tenders/search',
            params={'criteria': criteria}
        )

        if response.status_code == 200:
            data = response.json()
            if data.get('data'):
                return data['data'][0]['id']
        return None

    @retry_with_backoff()
    def create_tender(
        self,
        account_id: str,
        name: str,
        authority: str,
        value: float,
        award_date: str,
        owner_id: str,
        status: str = "L1",
        description: str = ""
    ) -> Optional[str]:
        """
        Create a new tender in Zoho.

        Args:
            account_id: Linked account ID
            name: Tender name (usually tender number or BRR)
            authority: Beneficiary name
            value: Tender amount
            award_date: Contract date
            owner_id: Owner user ID
            status: Tender status (L1, Participant)
            description: Optional description

        Returns:
            Tender ID if created, None otherwise
        """
        payload = {
            "data": [{
                "Name": name,
                "Contractor": {"id": account_id},
                "Beneficiary_Name": str(authority) if authority else "",
                "Tender_Amount": float(value) if value else 0.0,
                "Award_Date": str(award_date) if award_date else None,
                "Tender_Status": status,
                "Owner": {"id": owner_id}
            }]
        }

        if description:
            payload["data"][0]["Description"] = description[:32000]

        # Remove None values
        payload["data"][0] = {k: v for k, v in payload["data"][0].items() if v is not None}

        response = self._make_request('POST', 'Tenders', json=payload)

        if response.status_code in [200, 201]:
            data = response.json()
            if data.get('data') and data['data'][0].get('status') == 'success':
                tender_id = data['data'][0]['details']['id']
                logger.info(f"Created tender: {tender_id}")
                return tender_id

        logger.error(f"Failed to create tender: {response.text[:200]}")
        return None

    # =========================================================================
    # Task Operations
    # =========================================================================

    @retry_with_backoff()
    def search_task(self, subject: str, account_id: Optional[str] = None) -> Optional[str]:
        """
        Search for a task by subject.

        Args:
            subject: Task subject
            account_id: Account ID to filter by

        Returns:
            Task ID if found, None otherwise
        """
        if account_id:
            criteria = f"((Subject:equals:{subject})and(What_Id:equals:{account_id}))"
        else:
            criteria = f"(Subject:equals:{subject})"

        response = self._make_request(
            'GET',
            'Tasks/search',
            params={'criteria': criteria}
        )

        if response.status_code == 200:
            data = response.json()
            if data.get('data'):
                return data['data'][0]['id']
        return None

    @retry_with_backoff()
    def create_task(
        self,
        account_id: str,
        subject: str,
        description: str,
        owner_id: str,
        status: str = "L1",
        priority: str = "High",
        value_display: str = "",
        beneficiary: str = "",
        dataset: str = "L1 - performance Bond"
    ) -> Optional[str]:
        """
        Create a new task in Zoho.

        Args:
            account_id: Linked account ID
            subject: Task subject
            description: Task description
            owner_id: Owner user ID
            status: Tender status
            priority: Task priority
            value_display: Formatted value for display
            beneficiary: Beneficiary name
            dataset: Dataset classification

        Returns:
            Task ID if created, None otherwise
        """
        payload = {
            "data": [{
                "Subject": subject,
                "What_Id": {"id": account_id},
                "$se_module": "Accounts",
                "Status": "Not Started",
                "Priority": priority,
                "Description": description[:32000] if description else "",
                "Owner": {"id": owner_id},
                "Tender_Status": status,
                "Dataset": dataset
            }]
        }

        if value_display:
            payload["data"][0]["Tender_Value"] = value_display

        if beneficiary:
            payload["data"][0]["Beneficiary"] = str(beneficiary)[:255]

        response = self._make_request('POST', 'Tasks', json=payload)

        if response.status_code in [200, 201]:
            data = response.json()
            if data.get('data') and data['data'][0].get('status') == 'success':
                task_id = data['data'][0]['details']['id']
                logger.info(f"Created task: {task_id}")
                return task_id

        logger.error(f"Failed to create task: {response.text[:200]}")
        return None

    # =========================================================================
    # Note Operations
    # =========================================================================

    @retry_with_backoff()
    def create_note(
        self,
        parent_id: str,
        module: str,
        content: str,
        title: str = "Tender Details"
    ) -> bool:
        """
        Create a note attached to a record.

        Args:
            parent_id: Parent record ID
            module: Parent module (Accounts, Tenders, etc.)
            content: Note content
            title: Note title

        Returns:
            True if created successfully
        """
        if not content:
            return True

        payload = {
            "data": [{
                "Note_Title": title,
                "Note_Content": content[:32000],
                "Parent_Id": parent_id,
                "$se_module": module
            }]
        }

        response = self._make_request('POST', 'Notes', json=payload)

        if response.status_code in [200, 201]:
            logger.info(f"Created note for {module}/{parent_id}")
            return True

        logger.error(f"Failed to create note: {response.text[:200]}")
        return False


# Singleton client instance
_client: Optional[ZohoClient] = None


def get_client() -> ZohoClient:
    """Get or create the Zoho client instance."""
    global _client
    if _client is None:
        _client = ZohoClient()
    return _client
