"""Read-only proof of a completed World Bank extraction batch.

A batch is complete only if it contains exactly one successful, nonempty
record for countries and each of the four configured indicator entities.
"""
from datetime import datetime, timezone
from pathlib import Path

EXPECTED_ENTITIES = frozenset((
    'countries', 'NY.GDP.MKTP.CD', 'NY.GDP.MKTP.KD.ZG',
    'FP.CPI.TOTL.ZG', 'NE.TRD.GNFS.ZS',
))


def last_complete_ingestion(database_path: Path | None):
    """Return (UTC datetime, batch ID, issue) without writing to the DB.

    The World Bank ETL stores naive UTC timestamps. Missing/unreadable logs
    return an issue, not a fabricated refresh date.
    """
    if database_path is None:
        return None, None, 'active database unavailable for ingestion verification'
    try:
        import duckdb
        with duckdb.connect(str(database_path), read_only=True) as connection:
            rows = connection.execute('''
                SELECT batch_id, MAX(finished_at) AS completed_at
                FROM bronze_raw.ingestion_log
                GROUP BY batch_id
                HAVING COUNT(*) = 5
                   AND COUNT(DISTINCT entity) = 5
                   AND SUM(CASE WHEN status = 'SUCCESS'
                                AND rows_fetched > 0 THEN 1 ELSE 0 END) = 5
                   AND SUM(CASE WHEN entity IN (
                        'countries', 'NY.GDP.MKTP.CD', 'NY.GDP.MKTP.KD.ZG',
                        'FP.CPI.TOTL.ZG', 'NE.TRD.GNFS.ZS'
                       ) THEN 1 ELSE 0 END) = 5
                ORDER BY completed_at DESC
                LIMIT 1
            ''').fetchall()
    except (ImportError, Exception):
        return None, None, 'ingestion history unavailable or unreadable'
    if not rows:
        return None, None, 'no complete successful ingestion batch found'
    batch_id, completed_at = rows[0]
    if not isinstance(completed_at, datetime):
        return None, None, 'ingestion completion timestamp invalid'
    completed_at = (completed_at.replace(tzinfo=timezone.utc)
                    if completed_at.tzinfo is None
                    else completed_at.astimezone(timezone.utc))
    return completed_at, batch_id, None
