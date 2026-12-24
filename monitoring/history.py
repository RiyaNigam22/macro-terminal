import json, os
from pathlib import Path

def read_history(path:Path,limit=1000):
    if not path.is_file():return []
    records=[]
    try:
        with path.open(encoding='utf-8') as f:
            for line in f:
                try:
                    item=json.loads(line)
                    if isinstance(item,dict) and item.get('run_id'):records.append(item)
                except json.JSONDecodeError:continue
    except OSError:return []
    return records[-limit:]

def append_history(path:Path, record:dict):
    """One JSONL record via O_APPEND. Caller serializes writers with pipeline lock."""
    path.parent.mkdir(parents=True,exist_ok=True)
    payload=(json.dumps(record,separators=(',',':'),ensure_ascii=False)+'\n').encode()
    fd=os.open(str(path),os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
    try:
        with os.fdopen(fd,'ab',closefd=True) as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        raise
