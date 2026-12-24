from datetime import datetime,timezone
from pathlib import Path
from .config import Config
from .schemas import Check, Alert, HealthResponse
from .collectors.pipeline import read_status
from .collectors.database import pointer_target,inspect_database
from .collectors.dbt import inspect_dbt
from .collectors.freshness import last_complete_ingestion
from .history import read_history
from .process_check import check_lock

def utc_now():return datetime.now(timezone.utc)
def parse_time(value):
    try:
        dt=datetime.fromisoformat(value.replace('Z','+00:00'))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except (ValueError,TypeError,AttributeError):return None

class MonitoringService:
    def __init__(self,config:Config|None=None,probe=None):
        self.config=config or Config.from_env()
        self.probe=probe

    def snapshot(self):
        c=self.config
        now=utc_now()
        checks=[]
        def add(id,status,message,**meta):checks.append(Check(id=id,status=status,message=message,metadata=meta))
        run,problem=read_status(c.status)
        history=read_history(c.history)
        if problem:add('pipeline','UNKNOWN',problem)
        else:
            status=run['status']
            if status=='FAILED':add('pipeline','CRITICAL','latest pipeline execution failed')
            elif status=='SUCCESS':add('pipeline','HEALTHY','latest pipeline completed')
            elif status=='RUNNING':
                started=parse_time(run.get('started_at_utc'))
                elapsed=(now-started).total_seconds()/60 if started else None
                if elapsed is not None and elapsed>c.timeout_minutes:add('pipeline','CRITICAL','pipeline execution exceeded timeout')
                else:add('pipeline','WARNING','pipeline running or interrupted; verify process',elapsed_minutes=elapsed)
            else:add('pipeline','UNKNOWN','unrecognized pipeline state')
        lock_status, lock_message, lock_meta = check_lock(c.lock, run)
        add('lock',lock_status,lock_message,**lock_meta)
        target,ptr_problem=pointer_target(c.pointer,c.data)
        if ptr_problem:add('pointer','CRITICAL',ptr_problem)
        else:add('pointer','HEALTHY','active database pointer valid',version=target.name)
        db=inspect_database(target)
        add('database',db['status'],db['message'])
        if run and target and run.get('active_database') != target.name:
            add('publication','WARNING','pointer differs from latest recorded run; possible rollback or external publication')
        dbt=inspect_dbt(c.dbt_results,run)
        add('dbt',dbt['status'],dbt.get('message','dbt build validated'))
        # Prefer the source ingestion ledger: a skip-ETL publish can still carry
        # a verified full extraction from an earlier run.
        ingestion_at, ingestion_batch, ingestion_issue = last_complete_ingestion(target)
        completed=[x for x in history if x.get('status')=='SUCCESS' and x.get('skip_etl') is False]
        if run and run.get('status')=='SUCCESS' and run.get('skip_etl') is False:
            completed.append(run)
        recorded_dates=[parse_time(x.get('finished_at_utc')) for x in completed]
        recorded_dates=[d for d in recorded_dates if d and d<=now]
        if ingestion_at and ingestion_at<=now:
            age=(now-ingestion_at).total_seconds()/86400
            add('freshness','WARNING' if age>c.freshness_days else 'HEALTHY',
                'last complete World Bank ingestion is overdue' if age>c.freshness_days else 'complete World Bank ingestion batch verified',
                age_days=round(age,2),batch_id=ingestion_batch,source='bronze_raw.ingestion_log',
                completed_at_utc=ingestion_at.isoformat())
        elif recorded_dates:
            age=(now-max(recorded_dates)).total_seconds()/86400
            add('freshness','WARNING' if age>c.freshness_days else 'HEALTHY',
                'last recorded full ETL run is overdue' if age>c.freshness_days else 'recent full ETL run recorded',
                age_days=round(age,2),source='pipeline_run_history')
        else:
            add('freshness','UNKNOWN',
                'no verifiable successful full ETL run recorded',
                ingestion_issue=ingestion_issue or 'ingestion timestamp is in the future')
        priority={'CRITICAL':3,'WARNING':2,'UNKNOWN':1,'HEALTHY':0}
        overall=max(checks,key=lambda x:priority[x.status]).status
        alerts=[Alert(id=x.id,severity=x.status,message=x.message) for x in checks if x.status in ('CRITICAL','WARNING')]
        return HealthResponse(overall_status=overall,checked_at_utc=now.isoformat(),checks=checks,
            alerts=alerts,pipeline=run or {},database={'active_version':target.name if target else None,**db},dbt=dbt)

    def executions(self,limit=10):return read_history(self.config.history,limit)

    def stored_alerts(self,limit=100):
        from .alert_store import AlertStore
        store=AlertStore(self.config.alert_db)
        try:return store.list(limit)
        finally:store.close()

