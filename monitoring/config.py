from dataclasses import dataclass
from pathlib import Path
import os

@dataclass(frozen=True)
class Config:
    root: Path
    freshness_days: int = 8
    timeout_minutes: int = 120

    @classmethod
    def from_env(cls):
        return cls(Path(os.getenv('MONITOR_ROOT', str(Path(__file__).resolve().parents[1]))).resolve(),
                   int(os.getenv('MONITOR_FRESHNESS_DAYS','8')),
                   int(os.getenv('MONITOR_TIMEOUT_MINUTES','120')))

    @property
    def data(self): return self.root / 'data'
    @property
    def status(self): return self.data / 'pipeline_status.json'
    @property
    def history(self): return self.data / 'monitoring' / 'history.jsonl'
    @property
    def pointer(self): return self.data / 'active_database.txt'
    @property
    def lock(self): return self.data / '.pipeline.lock'
    @property
    def dbt_results(self): return self.root / 'dbt_project' / 'target' / 'run_results.json'

    @property
    def alert_db(self): return self.data / 'monitoring' / 'alerts.sqlite3'
