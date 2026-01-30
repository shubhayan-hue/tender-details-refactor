"""
Database connection management for Tender Sync.
Provides connection pooling and common database operations.
"""

import logging
from typing import Optional, List, Dict, Any
from contextlib import contextmanager

import mysql.connector
from mysql.connector import pooling

from .config import db_config

logger = logging.getLogger('tender_sync.database')

# Global connection pool
_pool: Optional[pooling.MySQLConnectionPool] = None


def init_pool() -> pooling.MySQLConnectionPool:
    """Initialize the connection pool."""
    global _pool
    if _pool is None:
        logger.info("Initializing database connection pool...")
        _pool = mysql.connector.pooling.MySQLConnectionPool(**db_config.to_pool_dict())
        logger.info("Database pool initialized")
    return _pool


def get_pool() -> pooling.MySQLConnectionPool:
    """Get or create the connection pool."""
    if _pool is None:
        return init_pool()
    return _pool


@contextmanager
def get_connection():
    """
    Context manager for database connections.

    Usage:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT ...")
    """
    pool = get_pool()
    conn = pool.get_connection()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def get_cursor(dictionary: bool = True):
    """
    Context manager for database cursor.

    Usage:
        with get_cursor() as cursor:
            cursor.execute("SELECT ...")
            rows = cursor.fetchall()
    """
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=dictionary)
        try:
            yield cursor
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


def get_single_connection() -> mysql.connector.MySQLConnection:
    """
    Get a single (non-pooled) connection.
    Caller is responsible for closing.
    """
    return mysql.connector.connect(**db_config.to_dict())


def ensure_tables():
    """Create required tables if they don't exist."""
    with get_connection() as conn:
        cursor = conn.cursor()

        # Configuration tables
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sync_config (
                config_key VARCHAR(50) PRIMARY KEY,
                config_value TEXT NOT NULL,
                description VARCHAR(255)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS excluded_beneficiaries (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                reason VARCHAR(255),
                active BOOLEAN DEFAULT TRUE,
                UNIQUE KEY unique_name (name)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS target_agencies (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(255) NOT NULL
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)

        # Main data tables
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tenders (
                brr BIGINT PRIMARY KEY,
                `row_number` INT,
                authority LONGTEXT,
                status VARCHAR(255),
                city VARCHAR(255),
                state VARCHAR(255),
                tender_no LONGTEXT,
                tender_id VARCHAR(255),
                tender_brief LONGTEXT,
                tender_value DECIMAL(20, 2),
                contract_value DECIMAL(20, 2),
                submission_date DATE,
                contract_date DATE,
                completion_duration VARCHAR(255),
                information_source_url LONGTEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tender_details (
                tender_brr BIGINT PRIMARY KEY,
                work_detail LONGTEXT
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tender_participants (
                id INT AUTO_INCREMENT PRIMARY KEY,
                tender_brr BIGINT,
                sr_no VARCHAR(50),
                name LONGTEXT,
                clean_name VARCHAR(500),
                match_key VARCHAR(500),
                is_awarded BOOLEAN,
                technical_bid VARCHAR(255),
                financial_bid VARCHAR(255),
                aoc_flag VARCHAR(50),
                bid_value VARCHAR(255),
                `rank` VARCHAR(50),
                analytics_url LONGTEXT,
                INDEX idx_tender_brr (tender_brr),
                INDEX idx_match_key (match_key)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tender_documents (
                id INT AUTO_INCREMENT PRIMARY KEY,
                tender_brr BIGINT,
                file_name LONGTEXT,
                url LONGTEXT,
                INDEX idx_tender_brr (tender_brr)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)

        # Sync tracking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sync_log (
                id INT AUTO_INCREMENT PRIMARY KEY,
                sync_type VARCHAR(50) NOT NULL,
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP NULL,
                status VARCHAR(20) DEFAULT 'running',
                records_processed INT DEFAULT 0,
                records_synced INT DEFAULT 0,
                records_failed INT DEFAULT 0,
                error_message TEXT,
                INDEX idx_sync_type (sync_type),
                INDEX idx_started_at (started_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
        """)

        conn.commit()
        cursor.close()
        logger.info("Database tables verified/created")


def seed_config_data():
    """Insert default configuration data."""
    with get_connection() as conn:
        cursor = conn.cursor()

        # Default sync config
        config_defaults = [
            ('VALUE_MIN_L1', '30000000', 'Minimum value for L1 sync: 3 Crores'),
            ('VALUE_MIN_PARTICIPANT', '100000000', 'Minimum value for participant sync: 10 Crores'),
            ('VALUE_MAX', '5000000000', 'Maximum value: 500 Crores'),
            ('MAX_WINNERS_EXCLUDE', '2', 'Skip tenders with 2+ winners'),
        ]

        for key, value, desc in config_defaults:
            cursor.execute("""
                INSERT IGNORE INTO sync_config (config_key, config_value, description)
                VALUES (%s, %s, %s)
            """, (key, value, desc))

        # Default excluded beneficiaries
        excluded_defaults = [
            ('Indian Oil Corporation Limited', 'IOCL - excluded per business rules'),
            ('Public Works Department', 'PWD - excluded per business rules'),
            ('Gas Authority Of India Limited', 'GAIL - excluded per business rules'),
        ]

        for name, reason in excluded_defaults:
            cursor.execute("""
                INSERT IGNORE INTO excluded_beneficiaries (name, reason)
                VALUES (%s, %s)
            """, (name, reason))

        conn.commit()
        cursor.close()
        logger.info("Configuration data seeded")


def get_excluded_beneficiaries() -> List[str]:
    """Get list of excluded beneficiary names."""
    with get_cursor() as cursor:
        cursor.execute("""
            SELECT name FROM excluded_beneficiaries WHERE active = TRUE
        """)
        return [row['name'] for row in cursor.fetchall()]


def get_config_value(key: str, default: str = None) -> Optional[str]:
    """Get a configuration value from the database."""
    with get_cursor() as cursor:
        cursor.execute("""
            SELECT config_value FROM sync_config WHERE config_key = %s
        """, (key,))
        row = cursor.fetchone()
        return row['config_value'] if row else default


def get_target_agencies() -> str:
    """Get comma-separated list of target agencies for filtering."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SET SESSION group_concat_max_len = 1000000")
        cursor.execute("SELECT GROUP_CONCAT(name SEPARATOR ', ') as agencies FROM target_agencies")
        result = cursor.fetchone()
        cursor.close()

        if result and result[0]:
            value = result[0]
            if isinstance(value, bytes):
                return value.decode('utf-8')
            return value
        return ""


def get_existing_brrs() -> set:
    """Get set of all existing BRR numbers."""
    with get_cursor() as cursor:
        cursor.execute("SELECT brr FROM tenders")
        return {row['brr'] for row in cursor.fetchall()}


def log_sync_start(sync_type: str) -> int:
    """Log the start of a sync operation. Returns the log ID."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO sync_log (sync_type, status)
            VALUES (%s, 'running')
        """, (sync_type,))
        conn.commit()
        log_id = cursor.lastrowid
        cursor.close()
        return log_id


def log_sync_complete(log_id: int, processed: int, synced: int, failed: int, error: str = None):
    """Log the completion of a sync operation."""
    with get_connection() as conn:
        cursor = conn.cursor()
        status = 'failed' if error else ('completed_with_errors' if failed > 0 else 'success')
        cursor.execute("""
            UPDATE sync_log
            SET completed_at = NOW(),
                status = %s,
                records_processed = %s,
                records_synced = %s,
                records_failed = %s,
                error_message = %s
            WHERE id = %s
        """, (status, processed, synced, failed, error, log_id))
        conn.commit()
        cursor.close()
