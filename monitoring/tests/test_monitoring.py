import json
from datetime import datetime,timezone,timedelta
from monitoring.config import Config
from monitoring.service import MonitoringService
from monitoring.collectors.database import pointer_target
from monitoring.history import append_history,read_history

def test_missing_files(tmp_path):
    s=MonitoringService(Config(tmp_path)).snapshot()
    assert s.overall_status=='CRITICAL'
    assert any(x.id=='pointer' for x in s.alerts)

def test_pointer_traversal(tmp_path):
    data=tmp_path/'data';data.mkdir()
    (data/'active_database.txt').write_text('../evil.duckdb')
    assert pointer_target(data/'active_database.txt',data)[0] is None

def test_skip_etl_does_not_establish_freshness(tmp_path):
    data=tmp_path/'data';data.mkdir()
    (data/'pipeline_status.json').write_text(json.dumps({'run_id':'r','status':'SUCCESS','skip_etl':True}))
    snap=MonitoringService(Config(tmp_path)).snapshot()
    assert next(c for c in snap.checks if c.id=='freshness').status=='UNKNOWN'

def test_history(tmp_path):
    p=tmp_path/'history.jsonl'
    append_history(p,{'run_id':'one','status':'SUCCESS'})
    with p.open('a') as f:f.write('not json\n')
    assert len(read_history(p))==1

def test_failure_alert(tmp_path):
    data=tmp_path/'data';data.mkdir()
    (data/'pipeline_status.json').write_text(json.dumps({'run_id':'r','status':'FAILED'}))
    s=MonitoringService(Config(tmp_path)).snapshot()
    assert any(a.id=='pipeline' and a.severity=='CRITICAL' for a in s.alerts)
