"""
TenderDetail.com Web Scraper.
Scrapes awarded tenders and stores them in the database.
"""

import re
import logging
from typing import Dict, List, Optional, Any
from urllib.parse import urljoin
from datetime import datetime
from dataclasses import dataclass, field

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

from ..core.config import scraper_config
from ..core.database import (
    get_connection, get_cursor, get_existing_brrs, get_target_agencies,
    log_sync_start, log_sync_complete
)
from ..core.text_utils import clean_name, generate_match_key, parse_date, clean_numeric

logger = logging.getLogger('tender_sync.scraper')


@dataclass
class ScraperResult:
    """Result of a scrape operation."""
    status: str = "success"
    new_tenders: int = 0
    updated_tenders: int = 0
    skipped: int = 0
    errors: int = 0
    total_processed: int = 0
    error_message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            'status': self.status,
            'new_tenders': self.new_tenders,
            'updated_tenders': self.updated_tenders,
            'skipped': self.skipped,
            'errors': self.errors,
            'total_processed': self.total_processed,
            'error_message': self.error_message
        }


class TenderDetailScraper:
    """
    Scraper for TenderDetail.com.

    Features:
    - Warm-up phase to initialize filters
    - Stops after consecutive existing tenders
    - Calculates clean_name and key for participants
    """

    BASE_URL = "https://www.tenderdetail.com"

    def __init__(self):
        self.config = scraper_config
        self.session: Optional[requests.Session] = None
        self.existing_brrs: set = set()

    def _create_session(self) -> requests.Session:
        """Create a session with retry strategy."""
        session = requests.Session()

        retry_strategy = Retry(
            total=5,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("https://", adapter)
        session.mount("http://", adapter)

        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": urljoin(self.BASE_URL, "/Account/LogOn")
        })

        return session

    def login(self) -> bool:
        """Authenticate with TenderDetail.com."""
        self.session = self._create_session()

        try:
            # Get login page first
            self.session.get(
                urljoin(self.BASE_URL, "/Account/LogOn"),
                timeout=10
            )

            # Submit credentials
            response = self.session.post(
                urljoin(self.BASE_URL, "/Account/LogOn"),
                data={
                    "UserName": self.config.username,
                    "Password": self.config.password
                },
                timeout=10
            )

            data = response.json()
            if data.get("Result") == 1:
                logger.info("Login successful")
                return True

            logger.error(f"Login failed: {data}")
            return False

        except Exception as e:
            logger.error(f"Login error: {e}")
            return False

    def _get_search_params(self, filters: dict) -> dict:
        """Get search parameters from the search form."""
        response = self.session.get(
            urljoin(self.BASE_URL, "/registeruser/tenderresultsearchtenders"),
            params={"ServiceType": "3", "nm": "+"},
            timeout=20
        )

        soup = BeautifulSoup(response.text, "html.parser")
        params = {}

        form = soup.find("form", id="formTenderResultFilterParams")
        if form:
            for input_tag in form.find_all("input"):
                name = input_tag.get("name")
                if name:
                    params[name] = input_tag.get("value", "")

        # Map filter keys to form parameters
        mapping = {
            "keyword_nm": "nm",
            "agency_agnm": "agnm",
            "state": "State",
            "contract_value_from": "tcf",
            "contract_value_to": "tct",
            "contract_date_from": "cdf",
            "contract_date_to": "cdt",
            "year": "Year"
        }

        for key, param in mapping.items():
            if filters.get(key):
                params[param] = filters[key]

        return params

    def _parse_tender(self, html: str, row_num: int) -> Optional[Dict]:
        """Parse tender details from HTML response."""
        soup = BeautifulSoup(html, "html.parser")

        data = {
            "brr": None,
            "row_number": row_num,
            "authority": None,
            "status": None,
            "city": None,
            "state": None,
            "tender_no": None,
            "tender_id": None,
            "tender_brief": None,
            "tender_value": None,
            "contract_value": None,
            "submission_date": None,
            "contract_date": None,
            "completion_duration": None,
            "work_detail": None,
            "information_source_url": None,
            "participants": [],
            "awarded_bidders": [],
            "result_documents": []
        }

        # Extract BRR
        for h in soup.find_all("h4", class_="info-box-number"):
            if "BRR" in h.get_text():
                match = re.search(r"BRR\s*:\s*(\d+)", h.get_text(), re.I)
                if match:
                    data["brr"] = int(match.group(1))
                break

        if not data["brr"]:
            return None

        # Extract header info
        header_box = soup.select_one(".successtxt2")
        if header_box:
            cols = header_box.select("div.col-md-6.col-sm-12.pb-2")

            if len(cols) > 0:
                span = cols[0].select_one("span")
                if span:
                    data["authority"] = span.get_text(strip=True)
                badge = cols[0].select_one("span.badge")
                if badge:
                    data["status"] = badge.get_text(strip=True)

            if len(cols) > 1:
                span = cols[1].select_one("span")
                if span:
                    parts = [x.strip() for x in span.get_text(" ").split(",")]
                    data["city"] = parts[0] if parts else None
                    data["state"] = parts[1] if len(parts) > 1 else None

            for col in cols[2:]:
                label = col.select_one("strong")
                value = col.select_one("span")
                if label and value:
                    label_text = label.get_text(strip=True).lower()
                    if "tender no" in label_text:
                        data["tender_no"] = value.get_text(" ", strip=True)
                    elif "tender id" in label_text:
                        data["tender_id"] = value.get_text(" ", strip=True)
                    elif "tender brief" in label_text:
                        data["tender_brief"] = value.get_text(" ", strip=True)

        # Extract values and dates
        for b in soup.select(".successtxt2 b"):
            label = b.get_text(" ").lower()
            value_elem = b.parent.find("label")

            if value_elem:
                val = value_elem.get_text(" ", strip=True)
            else:
                next_sib = b.next_sibling
                val = next_sib.strip() if isinstance(next_sib, str) else None

            if not val:
                continue

            if "tender value" in label:
                data["tender_value"] = clean_numeric(val)
            elif "contract value" in label:
                data["contract_value"] = clean_numeric(val)
            elif "submission date" in label:
                data["submission_date"] = parse_date(val)
            elif "contract date" in label:
                data["contract_date"] = parse_date(val)
            elif "completion date" in label:
                data["completion_duration"] = val

        # Extract awarded bidders
        awarded_section = soup.find(string=re.compile("Awarded Bidder"))
        if awarded_section:
            box = awarded_section.find_parent("div", class_="info-box-content")
            if box:
                data["awarded_bidders"] = [
                    s.get_text(" ", strip=True)
                    for s in box.select(".scrollable-container span.badge")
                ]

        # Extract participants
        participants_header = soup.find(string=re.compile("Participated Bidder List"))
        if participants_header:
            table = participants_header.find_parent("div", class_="box")
            if table:
                table = table.find("table")
                if table:
                    for tr in table.find_all("tr")[1:]:
                        tds = tr.find_all("td")
                        if len(tds) < 2:
                            continue

                        name = tds[1].get_text(" ", strip=True)

                        def get_badge(idx):
                            if len(tds) > idx:
                                badge = tds[idx].find("span", class_="badge")
                                if badge:
                                    return badge.get_text(" ", strip=True)
                            return "N/A"

                        participant = {
                            "sr_no": tds[0].get_text(strip=True),
                            "name": name,
                            "clean_name": clean_name(name),
                            "match_key": generate_match_key(name),
                            "is_awarded": name in data["awarded_bidders"],
                            "technical_bid": get_badge(3),
                            "financial_bid": get_badge(4),
                            "aoc_flag": get_badge(5),
                            "bid_value": tds[6].get_text(" ", strip=True) if len(tds) > 6 else None,
                            "rank": tds[7].get_text(strip=True) if len(tds) > 7 else None,
                            "analytics_url": None
                        }

                        if len(tds) > 2:
                            link = tds[2].find("a")
                            if link and link.get("href"):
                                participant["analytics_url"] = urljoin(self.BASE_URL, link["href"])

                        data["participants"].append(participant)

        # Extract work detail
        work_header = soup.find(string=re.compile("Work Detail"))
        if work_header:
            table = work_header.find_parent("div", class_="box")
            if table:
                table = table.find("table")
                if table:
                    data["work_detail"] = table.get_text(" ", strip=True)

        # Extract information source URL
        info_header = soup.find(string=re.compile("Information Source"))
        if info_header:
            box = info_header.find_parent("div", class_="box")
            if box:
                link = box.find("a")
                if link:
                    data["information_source_url"] = link["href"]

        # Extract documents
        docs_header = soup.find(string=re.compile("View Original Notice"))
        if docs_header:
            box = docs_header.find_parent("div", class_="box")
            if box:
                tab = box.find("div", id="tab_1")
                if tab:
                    for tr in tab.find_all("tr")[1:]:
                        tds = tr.find_all("td")
                        if len(tds) >= 2:
                            link = tds[0].find("a")
                            if link:
                                data["result_documents"].append({
                                    "url": urljoin(self.BASE_URL, link["href"]),
                                    "file_name": tds[1].get_text(" ", strip=True)
                                })

        return data

    def _save_tender(self, tender: Dict) -> bool:
        """Save tender to database."""
        try:
            with get_connection() as conn:
                cursor = conn.cursor()

                # Insert main tender
                cursor.execute("""
                    INSERT INTO tenders (
                        brr, `row_number`, authority, status, city, state,
                        tender_no, tender_id, tender_brief,
                        tender_value, contract_value, submission_date, contract_date,
                        completion_duration, information_source_url
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s
                    ) ON DUPLICATE KEY UPDATE updated_at = NOW()
                """, (
                    tender['brr'], tender['row_number'], tender['authority'],
                    tender['status'], tender['city'], tender['state'],
                    tender['tender_no'], tender['tender_id'], tender['tender_brief'],
                    tender['tender_value'], tender['contract_value'],
                    tender['submission_date'], tender['contract_date'],
                    tender['completion_duration'], tender['information_source_url']
                ))

                # Insert work detail
                cursor.execute("""
                    INSERT INTO tender_details (tender_brr, work_detail)
                    VALUES (%s, %s)
                    ON DUPLICATE KEY UPDATE work_detail = VALUES(work_detail)
                """, (tender['brr'], tender['work_detail']))

                # Delete and re-insert participants
                cursor.execute(
                    "DELETE FROM tender_participants WHERE tender_brr = %s",
                    (tender['brr'],)
                )

                if tender['participants']:
                    cursor.executemany("""
                        INSERT INTO tender_participants (
                            tender_brr, sr_no, name, clean_name, match_key,
                            is_awarded, technical_bid, financial_bid,
                            aoc_flag, bid_value, `rank`, analytics_url
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, [
                        (
                            tender['brr'], p['sr_no'], p['name'], p['clean_name'], p['match_key'],
                            p['is_awarded'], p['technical_bid'], p['financial_bid'],
                            p['aoc_flag'], p['bid_value'], p['rank'], p['analytics_url']
                        )
                        for p in tender['participants']
                    ])

                # Delete and re-insert documents
                cursor.execute(
                    "DELETE FROM tender_documents WHERE tender_brr = %s",
                    (tender['brr'],)
                )

                if tender['result_documents']:
                    cursor.executemany("""
                        INSERT INTO tender_documents (tender_brr, file_name, url)
                        VALUES (%s, %s, %s)
                    """, [
                        (tender['brr'], d['file_name'], d['url'])
                        for d in tender['result_documents']
                    ])

                conn.commit()
                cursor.close()
                return True

        except Exception as e:
            logger.error(f"Database error for BRR {tender.get('brr')}: {e}")
            return False

    def run(self, max_rows: int = None) -> ScraperResult:
        """
        Run the scraper.

        Args:
            max_rows: Maximum rows to process (default from config)

        Returns:
            ScraperResult object
        """
        result = ScraperResult()
        log_id = log_sync_start('scraper')

        max_rows = max_rows or self.config.max_daily_rows

        try:
            logger.info("=" * 70)
            logger.info("TENDER SCRAPER STARTED")
            logger.info(f"Time: {datetime.now()}")
            logger.info("=" * 70)

            # Login
            if not self.login():
                result.status = "failed"
                result.error_message = "Login failed"
                log_sync_complete(log_id, 0, 0, 0, "Login failed")
                return result

            # Load existing BRRs
            logger.info("Loading existing BRRs...")
            self.existing_brrs = get_existing_brrs()
            logger.info(f"Cache loaded: {len(self.existing_brrs)} known tenders")

            # Get filters
            agencies = get_target_agencies()
            logger.info(f"Filter agencies: {len(agencies)} chars")

            filters = {
                "contract_value_from": str(self.config.contract_value_min),
                "contract_value_to": "",
                "agency_agnm": agencies
            }

            base_params = self._get_search_params(filters)
            logger.info("Search context loaded")

            # Phase 1: Warm-up
            logger.info(f"\nPHASE 1: Warming up ({self.config.warmup_rows} rows)...")
            for row in range(1, self.config.warmup_rows + 1):
                payload = base_params.copy()
                payload["RowNumber"] = str(row)
                payload["TotalCount"] = "0"

                try:
                    self.session.post(
                        urljoin(self.BASE_URL, "/RegisterUser/GetSearchTenderResultDetail"),
                        data=payload,
                        timeout=20
                    )
                    if row % 5 == 0:
                        logger.info(f"  Warmed up row {row}")
                except Exception:
                    pass

            # Phase 2: Real execution
            logger.info("-" * 60)
            logger.info("PHASE 2: Scanning tenders...")
            logger.info("-" * 60)

            consecutive_existing = 0

            for row in range(1, max_rows + 1):
                payload = base_params.copy()
                payload["RowNumber"] = str(row)
                payload["TotalCount"] = str(max_rows)

                try:
                    response = self.session.post(
                        urljoin(self.BASE_URL, "/RegisterUser/GetSearchTenderResultDetail"),
                        data=payload,
                        timeout=20
                    )

                    # Check for session expiry
                    if "Member Login" in response.text:
                        logger.warning("Session expired, re-logging...")
                        if not self.login():
                            break
                        response = self.session.post(
                            urljoin(self.BASE_URL, "/RegisterUser/GetSearchTenderResultDetail"),
                            data=payload,
                            timeout=20
                        )

                except Exception as e:
                    logger.warning(f"Network error row {row}: {e}")
                    result.errors += 1
                    continue

                tender = self._parse_tender(response.text, row)
                result.total_processed += 1

                if not tender:
                    logger.warning(f"Empty result at row {row}")
                    consecutive_existing += 1
                else:
                    brr = tender['brr']

                    if brr in self.existing_brrs:
                        consecutive_existing += 1
                        logger.debug(f"Row {row}: BRR {brr} exists")
                        result.skipped += 1
                    else:
                        consecutive_existing = 0
                        if self._save_tender(tender):
                            logger.info(f"Row {row}: NEW TENDER (BRR {brr})")
                            result.new_tenders += 1
                            self.existing_brrs.add(brr)
                        else:
                            result.errors += 1

                # Stop condition
                if consecutive_existing >= self.config.consecutive_existing_limit:
                    logger.info("=" * 60)
                    logger.info("UPDATE COMPLETE")
                    logger.info(f"Found {consecutive_existing} existing tenders in a row")
                    logger.info(f"Total new tenders: {result.new_tenders}")
                    logger.info("=" * 60)
                    break

            log_sync_complete(log_id, result.total_processed, result.new_tenders, result.errors)

        except Exception as e:
            logger.error(f"Critical error: {e}")
            result.status = "failed"
            result.error_message = str(e)
            log_sync_complete(log_id, 0, 0, 0, str(e))

        return result
