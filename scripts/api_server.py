"""
Flask API Server for Cloud Run.

Exposes the tender sync operations as HTTP endpoints.
This is the entry point for n8n HTTP Request nodes.

Endpoints:
    GET  /health           - Health check
    POST /scrape           - Run tender scraper
    POST /sync-winners     - Sync L1 winners to Zoho
    POST /sync-participants - Sync participants to Zoho
"""

import os
import sys
import logging
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from flask import Flask, request, jsonify

from tender_sync.scraper.tender_detail import TenderDetailScraper
from tender_sync.sync.winner_sync import WinnerSyncService
from tender_sync.sync.participant_sync import ParticipantSyncService
from tender_sync.core.database import ensure_tables, seed_config_data

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger('tender_sync.api')

# Create Flask app
app = Flask(__name__)


@app.before_request
def initialize():
    """Ensure database is ready before handling requests."""
    if not hasattr(app, '_initialized'):
        try:
            ensure_tables()
            seed_config_data()
            app._initialized = True
            logger.info("Database initialized")
        except Exception as e:
            logger.error(f"Database initialization failed: {e}")


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "service": "tender-sync",
        "version": "1.0.0"
    })


@app.route('/scrape', methods=['POST'])
def scrape():
    """
    Scrape tenders from TenderDetail.com.

    Request Body:
        {
            "max_rows": 5000  // optional, default 5000
        }

    Response:
        {
            "status": "success",
            "new_tenders": 45,
            "skipped": 120,
            "errors": 0,
            "total_processed": 165
        }
    """
    try:
        data = request.json or {}
        max_rows = data.get('max_rows', 5000)

        logger.info(f"Starting scrape (max_rows={max_rows})")

        scraper = TenderDetailScraper()
        result = scraper.run(max_rows=max_rows)

        logger.info(f"Scrape complete: {result.new_tenders} new tenders")
        return jsonify(result.to_dict())

    except Exception as e:
        logger.error(f"Scrape failed: {e}")
        return jsonify({
            "status": "failed",
            "error_message": str(e)
        }), 500


@app.route('/sync-winners', methods=['POST'])
def sync_winners():
    """
    Sync L1 winners to Zoho CRM.

    Request Body:
        {
            "lookback_days": 10,  // optional, default 10
            "dates": ["2024-01-15", "2024-01-16"],  // optional, overrides lookback_days
            "dry_run": false  // optional, default false
        }

    Response:
        {
            "status": "success",
            "synced": 85,
            "failed": 2,
            "new_accounts": 12,
            "new_tenders": 85,
            "new_tasks": 85,
            "sdr_distribution": {"...490001": 45, "...737001": 40}
        }
    """
    try:
        data = request.json or {}
        lookback_days = data.get('lookback_days', 10)
        specific_dates = data.get('dates')
        dry_run = data.get('dry_run', False)

        logger.info(f"Starting winner sync (lookback_days={lookback_days}, dry_run={dry_run})")

        service = WinnerSyncService(dry_run=dry_run)
        result = service.run(
            lookback_days=lookback_days,
            specific_dates=specific_dates
        )

        logger.info(f"Winner sync complete: {result.synced} synced, {result.failed} failed")
        return jsonify(result.to_dict())

    except Exception as e:
        logger.error(f"Winner sync failed: {e}")
        return jsonify({
            "status": "failed",
            "error_message": str(e)
        }), 500


@app.route('/sync-participants', methods=['POST'])
def sync_participants():
    """
    Sync tender participants to Zoho CRM.

    Request Body:
        {
            "lookback_days": 3,  // optional, default 3
            "dates": ["2024-01-15"],  // optional, overrides lookback_days
            "dry_run": false,  // optional, default false
            "require_enrichment": true,  // optional, default true
            "create_tasks": true  // optional, default true
        }

    Response:
        {
            "status": "success",
            "total": 150,
            "synced": 85,
            "skipped": 60,
            "failed": 5,
            "new_accounts": 0,
            "new_tenders": 85,
            "new_tasks": 85
        }
    """
    try:
        data = request.json or {}
        lookback_days = data.get('lookback_days', 3)
        specific_dates = data.get('dates')
        dry_run = data.get('dry_run', False)
        require_enrichment = data.get('require_enrichment', True)
        create_tasks = data.get('create_tasks', True)

        logger.info(f"Starting participant sync (lookback_days={lookback_days}, dry_run={dry_run})")

        service = ParticipantSyncService(
            dry_run=dry_run,
            require_enrichment=require_enrichment,
            create_tasks=create_tasks
        )
        result = service.run(
            lookback_days=lookback_days,
            specific_dates=specific_dates
        )

        logger.info(f"Participant sync complete: {result.synced} synced, {result.failed} failed")
        return jsonify(result.to_dict())

    except Exception as e:
        logger.error(f"Participant sync failed: {e}")
        return jsonify({
            "status": "failed",
            "error_message": str(e)
        }), 500


@app.route('/backfill-keys', methods=['POST'])
def backfill_keys():
    """
    Backfill clean_name and key columns for existing participants.

    Request Body:
        {
            "batch_size": 1000  // optional, default 1000
        }

    Response:
        {
            "status": "success",
            "updated": 5000
        }
    """
    try:
        from tender_sync.core.database import get_connection
        from tender_sync.core.text_utils import clean_name, generate_match_key

        data = request.json or {}
        batch_size = data.get('batch_size', 1000)

        logger.info("Starting backfill of participant keys")

        updated = 0

        with get_connection() as conn:
            cursor = conn.cursor(dictionary=True)

            # Get participants without keys
            cursor.execute("""
                SELECT id, name FROM tender_participants
                WHERE clean_name IS NULL OR match_key IS NULL
                LIMIT %s
            """, (batch_size,))

            participants = cursor.fetchall()
            logger.info(f"Found {len(participants)} participants to backfill")

            for p in participants:
                clean = clean_name(p['name'])
                m_key = generate_match_key(p['name'])

                cursor.execute("""
                    UPDATE tender_participants
                    SET clean_name = %s, match_key = %s
                    WHERE id = %s
                """, (clean, m_key, p['id']))

                updated += 1

            conn.commit()
            cursor.close()

        logger.info(f"Backfill complete: {updated} participants updated")

        return jsonify({
            "status": "success",
            "updated": updated
        })

    except Exception as e:
        logger.error(f"Backfill failed: {e}")
        return jsonify({
            "status": "failed",
            "error_message": str(e)
        }), 500


@app.errorhandler(404)
def not_found(e):
    return jsonify({
        "status": "error",
        "message": "Endpoint not found"
    }), 404


@app.errorhandler(500)
def server_error(e):
    return jsonify({
        "status": "error",
        "message": "Internal server error"
    }), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'

    logger.info(f"Starting API server on port {port}")
    app.run(host='0.0.0.0', port=port, debug=debug)
