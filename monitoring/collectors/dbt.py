import json
from pathlib import Path
from datetime import datetime,timezone

def inspect_dbt(path:Path, run:dict|None):
    try:
        artifact=json.loads(path.read_text(encoding='utf-8'))
        args=artifact.get('args',{})
        if args.get('which') != 'build':
            return {'status':'UNKNOWN','message':'latest dbt artifact is not a build'}
        stamp=artifact.get('metadata',{}).get('generated_at')
        if not stamp or not run or not run.get('started_at_utc') or not run.get('finished_at_utc'):
            return {'status':'UNKNOWN','message':'dbt artifact cannot be associated with a run'}
        def parse(s):return datetime.fromisoformat(s.replace('Z','+00:00')).astimezone(timezone.utc)
        if not parse(run['started_at_utc']) <= parse(stamp) <= parse(run['finished_at_utc']):
            return {'status':'UNKNOWN','message':'dbt artifact does not match latest run'}
        results=artifact.get('results',[])
        passed=sum(r.get('status') in ('pass','success') for r in results)
        failed=sum(r.get('status') in ('error','fail') for r in results)
        return {'status':'CRITICAL' if failed else ('HEALTHY' if results else 'UNKNOWN'),
                'passed':passed,'failed':failed,'total':len(results)}
    except (OSError,ValueError,TypeError,KeyError):
        return {'status':'UNKNOWN','message':'dbt artifact unavailable or malformed'}
