"""Durable monitoring operations; stdlib-only SQLite, safe for multiple processes."""
from __future__ import annotations
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def connect(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=15)
    db.execute('PRAGMA busy_timeout=15000')
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('''CREATE TABLE IF NOT EXISTS executions (
        run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT,
        status TEXT NOT NULL, stage TEXT, skip_etl INTEGER,
        payload TEXT NOT NULL, recorded_at TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS alerts (
        id TEXT PRIMARY KEY, severity TEXT NOT NULL, message TEXT NOT NULL,
        state TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
        recovered_at TEXT, occurrences INTEGER NOT NULL DEFAULT 1)''')
    db.commit()
    return db


def record_execution(path: Path, record: dict):
    if not record.get('run_id') or record.get('status') not in ('SUCCESS', 'FAILED', 'INTERRUPTED'):
        raise ValueError('only terminal pipeline states with a run_id can be recorded')
    with connect(path) as db:
        db.execute('''INSERT INTO executions VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(run_id) DO UPDATE SET
              finished_at=excluded.finished_at,status=excluded.status,
              stage=excluded.stage,payload=excluded.payload,recorded_at=excluded.recorded_at''',
            (record['run_id'], record.get('started_at_utc'), record.get('finished_at_utc'),
             record['status'], record.get('stage'), int(bool(record.get('skip_etl'))),
             json.dumps(record, default=str), timestamp()))


def executions(path: Path, limit=50):
    if not path.exists():
        return []
    with connect(path) as db:
        rows = db.execute('SELECT payload FROM executions ORDER BY recorded_at DESC, rowid DESC LIMIT ?',
                          (max(1, min(int(limit), 100)),)).fetchall()
    return [json.loads(r[0]) for r in rows]


def reconcile_alerts(path: Path, alerts):
    """Idempotent active/recovered alert state. Polling does not duplicate alerts."""
    now = timestamp()
    current = {a.id: a for a in alerts}
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        active = {row[0] for row in db.execute("SELECT id FROM alerts WHERE state='ACTIVE'")}
        for key, alert in current.items():
            row = db.execute('SELECT state, severity, message FROM alerts WHERE id=?', (key,)).fetchone()
            if row is None or row[0] == 'RECOVERED':
                db.execute('''INSERT INTO alerts(id,severity,message,state,first_seen,last_seen,recovered_at,occurrences)
                  VALUES (?,?,?,'ACTIVE',?,?,NULL,1)
                  ON CONFLICT(id) DO UPDATE SET severity=excluded.severity,message=excluded.message,
                  state='ACTIVE',first_seen=excluded.first_seen,last_seen=excluded.last_seen,
                  recovered_at=NULL,occurrences=alerts.occurrences+1''',
                  (key, alert.severity, alert.message, now, now))
            else:
                db.execute('UPDATE alerts SET severity=?,message=?,last_seen=? WHERE id=?',
                           (alert.severity, alert.message, now, key))
        for key in active - current.keys():
            db.execute("UPDATE alerts SET state='RECOVERED',recovered_at=?,last_seen=? WHERE id=?",
                       (now, now, key))


def list_alerts(path: Path, limit=100):
    if not path.exists():
        return []
    with connect(path) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT * FROM alerts ORDER BY (state=\'ACTIVE\') DESC,last_seen DESC LIMIT ?',
                          (max(1, min(int(limit), 500)),)).fetchall()
        return [dict(r) for r in rows]


def pid_alive(pid: int):
    if pid <= 0:
        return False
    if os.name == 'nt':
        try:
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                if not ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return None
                return code.value == 259  # STILL_ACTIVE
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:
            return None
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return None


def inspect_lock(path: Path, grace_seconds=30):
    if not path.exists():
        return 'HEALTHY', 'no execution lock', {}
    try:
        stat = path.stat()
        raw = path.read_text(encoding='utf-8')
    except OSError:
        return 'WARNING', 'execution lock cannot be read', {}
    fields = dict(line.split('=', 1) for line in raw.splitlines() if '=' in line)
    try:
        pid = int(fields.get('pid', ''))
    except ValueError:
        pid = 0
    alive = pid_alive(pid) if pid else None
    age = max(0, datetime.now(timezone.utc).timestamp() - stat.st_mtime)
    meta = {'pid': pid or None, 'run_id': fields.get('run_id'), 'age_seconds': round(age)}
    if alive is False:
        return 'CRITICAL', 'stale execution lock: owning process is not running', meta
    if alive is True:
        return 'HEALTHY', 'pipeline lock owned by a running process', meta
    if age < grace_seconds:
        return 'WARNING', 'execution lock being initialized', meta
    return 'WARNING', 'execution lock owner cannot be verified; investigate manually', meta
