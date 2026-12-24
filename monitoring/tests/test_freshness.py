from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import sys
from monitoring.collectors.freshness import last_complete_ingestion
from monitoring.config import Config
from monitoring.service import MonitoringService

class FakeConnection:
    def __init__(self, rows): self.rows=rows
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def execute(self, sql):
        assert 'bronze_raw.ingestion_log' in sql
        assert 'COUNT(DISTINCT entity) = 5' in sql
        assert 'rows_fetched > 0' in sql
        return self
    def fetchall(self):return self.rows

def test_complete_batch(monkeypatch,tmp_path):
    stamp=datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(minutes=5)
    monkeypatch.setitem(sys.modules,'duckdb',SimpleNamespace(connect=lambda *a,**k:FakeConnection([('batch1',stamp)])))
    result,batch,issue=last_complete_ingestion(tmp_path/'test.duckdb')
    assert batch=='batch1' and issue is None and result.tzinfo==timezone.utc

def test_incomplete_batch(monkeypatch,tmp_path):
    monkeypatch.setitem(sys.modules,'duckdb',SimpleNamespace(connect=lambda *a,**k:FakeConnection([])))
    result,batch,issue=last_complete_ingestion(tmp_path/'test.duckdb')
    assert result is None and batch is None and 'no complete' in issue

def test_read_error(monkeypatch,tmp_path):
    def fail(*args,**kwargs):raise OSError('locked')
    monkeypatch.setitem(sys.modules,'duckdb',SimpleNamespace(connect=fail))
    assert last_complete_ingestion(tmp_path/'test.duckdb')[0] is None
