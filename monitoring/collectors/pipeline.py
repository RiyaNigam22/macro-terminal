import json
from pathlib import Path

def read_status(path: Path):
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(raw,dict) or not isinstance(raw.get('status'),str):
            return None, 'invalid status structure'
        return raw, None
    except FileNotFoundError:
        return None, 'status file missing'
    except (OSError,UnicodeError,json.JSONDecodeError) as exc:
        return None, 'status file unreadable or malformed'
