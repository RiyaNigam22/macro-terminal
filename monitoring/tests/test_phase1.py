import json
from unittest.mock import patch
from monitoring.alert_store import AlertStore
from monitoring.schemas import Check
from monitoring.process_check import check_lock
from monitoring.worker import run_once
from monitoring.config import Config


def test_incident_dedup_and_recovery(tmp_path):
    store=AlertStore(tmp_path/'alerts.sqlite3')
    warning=[Check(id='freshness',status='WARNING',message='overdue')]
    assert store.reconcile(warning)==['freshness']
    assert store.reconcile(warning)==[]
    assert store.list()[0]['occurrences']==2
    assert store.reconcile([Check(id='freshness',status='UNKNOWN',message='unknown')])==[]
    assert store.list()[0]['state']=='OPEN'
    assert store.reconcile([Check(id='freshness',status='HEALTHY',message='ok')])==[]
    assert store.list()[0]['state']=='RESOLVED'
    assert store.reconcile(warning)==['freshness']
    store.close()


def test_escalation(tmp_path):
    store=AlertStore(tmp_path/'alerts.sqlite3')
    assert store.reconcile([Check(id='pipeline',status='WARNING',message='slow')])==['pipeline']
    assert store.reconcile([Check(id='pipeline',status='CRITICAL',message='dead')])==['pipeline']
    assert store.reconcile([Check(id='pipeline',status='CRITICAL',message='dead')])==[]
    store.close()


def test_stale_pid_lock(tmp_path):
    lock=tmp_path/'.pipeline.lock'
    lock.write_text('pid=999999999\nrun_id=abc\n')
    with patch('monitoring.process_check.pid_alive',return_value=False):
        status,_,_=check_lock(lock,{'status':'RUNNING','run_id':'abc'})
    assert status=='CRITICAL'


def test_missing_lock_during_running(tmp_path):
    assert check_lock(tmp_path/'missing',{'status':'RUNNING'})[0]=='CRITICAL'


def test_worker_deduplicates(tmp_path):
    config=Config(tmp_path)
    status, opened=run_once(config,send_email=False)
    assert status=='CRITICAL' and opened>0
    status, opened=run_once(config,send_email=False)
    assert opened==0
