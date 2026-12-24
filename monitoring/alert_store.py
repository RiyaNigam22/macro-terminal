"""SQLite-backed alert lifecycle; only the scheduled worker writes."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def stamp():
    return datetime.now(timezone.utc).isoformat()


class AlertStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path), timeout=15)
        self.connection.execute('PRAGMA busy_timeout=15000')
        self.connection.execute('PRAGMA journal_mode=WAL')
        self.connection.execute('''CREATE TABLE IF NOT EXISTS alerts (
          id TEXT PRIMARY KEY, severity TEXT NOT NULL, message TEXT NOT NULL,
          state TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
          occurrences INTEGER NOT NULL, resolved_at TEXT,
          last_notified TEXT)''')
        self.connection.commit()

    def reconcile(self, checks):
        """Deduplicate by check id; return only newly opened/escalated incidents."""
        active = {c.id: c for c in checks if c.status in ('WARNING', 'CRITICAL')}
        new = []
        with self.connection:
            existing = {r[0]: r for r in self.connection.execute(
                'SELECT id, severity, state FROM alerts').fetchall()}
            for key, check in active.items():
                old = existing.get(key)
                if old is None:
                    self.connection.execute('INSERT INTO alerts VALUES (?,?,?,?,?,?,?,?,?)',
                        (key, check.status, check.message, 'OPEN', stamp(), stamp(), 1, None, None))
                    new.append(key)
                elif old[2] == 'RESOLVED':
                    self.connection.execute('''UPDATE alerts SET severity=?,message=?,state='OPEN',
                        first_seen=?,last_seen=?,occurrences=occurrences+1,resolved_at=NULL,
                        last_notified=NULL WHERE id=?''',
                        (check.status,check.message,stamp(),stamp(),key))
                    new.append(key)
                else:
                    if old[1] != check.status and check.status == 'CRITICAL':
                        new.append(key)
                        self.connection.execute('UPDATE alerts SET last_notified=NULL WHERE id=?',(key,))
                    self.connection.execute('''UPDATE alerts SET severity=?,message=?,
                        last_seen=?,occurrences=occurrences+1 WHERE id=?''',
                        (check.status,check.message,stamp(),key))
            for key, old in existing.items():
                if old[2] == 'OPEN' and key not in active:
                    # UNKNOWN does not prove recovery. Only a healthy check can close it.
                    observed = next((c for c in checks if c.id == key), None)
                    if observed and observed.status == 'HEALTHY':
                        self.connection.execute("UPDATE alerts SET state='RESOLVED',resolved_at=?,last_seen=? WHERE id=?",
                                                (stamp(),stamp(),key))
        return new

    def list(self, limit=100):
        self.connection.row_factory = sqlite3.Row
        return [dict(x) for x in self.connection.execute(
            'SELECT * FROM alerts ORDER BY last_seen DESC LIMIT ?', (max(1,min(limit,500)),)).fetchall()]

    def mark_notified(self, ids):
        with self.connection:
            for key in ids:
                self.connection.execute('UPDATE alerts SET last_notified=? WHERE id=?',(stamp(),key))

    def close(self):
        self.connection.close()
