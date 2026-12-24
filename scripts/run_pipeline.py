#!/usr/bin/env python3
"""World Bank ETL -> dbt build/tests -> validated blue/green publication.

Run: python scripts/run_pipeline.py --start-year 1960 --end-year 2026
Logs: logs/pipeline/*.log
Status: data/pipeline_status.json
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
STAGING = DATA / 'macroeconomic_data_staging.duckdb'
DBT_DIR = ROOT / 'dbt_project'
LOCK = DATA / '.pipeline.lock'
STATUS = DATA / 'pipeline_status.json'
LOG_DIR = ROOT / 'logs' / 'pipeline'
HISTORY = DATA / 'monitoring' / 'history.jsonl'


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def active_version() -> str | None:
    pointer = DATA / 'active_database.txt'
    return pointer.read_text(encoding='utf-8').strip() or None if pointer.is_file() else None


def write_status(payload: dict) -> None:
    temp = DATA / f'.pipeline_status_{uuid.uuid4().hex}.tmp'
    try:
        temp.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
        os.replace(temp, STATUS)
    finally:
        temp.unlink(missing_ok=True)



def append_run_history(record: dict) -> None:
    """Append exactly one terminal result while holding the pipeline lock."""
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(record, separators=(',', ':'), ensure_ascii=False) + '\n').encode('utf-8')
    fd = os.open(str(HISTORY), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, 'wb') as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())


def log_line(message: str, handle) -> None:
    print(message, flush=True)
    handle.write(message + '\n')
    handle.flush()


def run_step(label: str, command: list[str], cwd: Path, handle, env: dict[str, str] | None = None) -> None:
    log_line(f'\n=== {label} ===', handle)
    log_line('Command: ' + ' '.join(command), handle)
    # Merge stderr into stdout and stream both to the console and persistent log.
    with subprocess.Popen(command, cwd=str(cwd), env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors='replace',
                          bufsize=1) as process:
        assert process.stdout is not None
        for line in process.stdout:
            log_line(line.rstrip('\r\n'), handle)
        return_code = process.wait()
    if return_code:
        raise RuntimeError(f'{label} failed with exit code {return_code}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start-year', type=int, default=1960)
    parser.add_argument('--end-year', type=int, default=datetime.now().year)
    parser.add_argument('--skip-etl', action='store_true',
                        help='Rebuild dbt from existing staging data; for controlled testing only')
    args = parser.parse_args()
    if args.start_year > args.end_year:
        parser.error('--start-year cannot exceed --end-year')

    DATA.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    log_path = LOG_DIR / f'{run_id}.log'

    # Acquire exclusive lock before reading/writing shared pipeline status or staging.
    try:
        fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        print(f'ERROR: {LOCK} already exists. Another pipeline may be running. '
              'Do not delete it until you have confirmed the other process has stopped.', file=sys.stderr)
        return 1
    except OSError as exc:
        print(f'ERROR: cannot create pipeline lock: {exc}', file=sys.stderr)
        return 1

    started = now()
    started_dt = datetime.now(timezone.utc)
    old_active = active_version()
    state = {
        'run_id': run_id, 'status': 'RUNNING', 'stage': 'preflight',
        'started_at_utc': started, 'finished_at_utc': None,
        'duration_seconds': None, 'start_year': args.start_year,
        'end_year': args.end_year, 'skip_etl': args.skip_etl,
        'previous_active_database': old_active,
        'active_database': old_active, 'log_file': str(log_path.relative_to(ROOT)),
        'error': None,
    }
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as lock_handle:
            lock_handle.write(f'pid={os.getpid()}\nrun_id={run_id}\n')
        with log_path.open('w', encoding='utf-8') as log_handle:
            try:
                write_status(state)
                log_line(f'Pipeline run: {run_id} (UTC {started})', log_handle)
                if not STAGING.is_file():
                    raise RuntimeError(f'Staging database missing: {STAGING}. Initialize it first.')
                if not (DBT_DIR / 'profiles.yml').is_file():
                    raise RuntimeError('dbt_project/profiles.yml is missing')
                if old_active and (DATA / old_active).resolve() == STAGING.resolve():
                    raise RuntimeError('Staging is currently active; refusing to modify it')

                if not args.skip_etl:
                    state['stage'] = 'etl'
                    write_status(state)
                    run_step('1/3 World Bank ETL', [
                        sys.executable, '-m', 'etl.extract_world_bank',
                        '--db-path', str(STAGING),
                        '--start-year', str(args.start_year),
                        '--end-year', str(args.end_year),
                    ], ROOT, log_handle)
                else:
                    log_line('\n=== 1/3 ETL skipped by request ===', log_handle)

                state['stage'] = 'dbt'
                write_status(state)
                env = os.environ.copy()
                env['DUCKDB_PATH'] = str(STAGING.resolve())
                run_step('2/3 dbt build and tests', [
                    str(Path(sys.executable).with_name('dbt.exe')) if os.name == 'nt' else str(Path(sys.executable).with_name('dbt')), '--warn-error', 'build', '--profiles-dir', '.',
                ], DBT_DIR, log_handle, env)

                state['stage'] = 'publish'
                write_status(state)
                run_step('3/3 Validate and publish', [
                    sys.executable, 'scripts/publish_database.py', '--data-dir', str(DATA),
                ], ROOT, log_handle)

                state['status'] = 'SUCCESS'
                state['stage'] = 'complete'
                state['active_database'] = active_version()
                log_line(f'\nSUCCESS: published {state["active_database"]}', log_handle)
                return 0
            except Exception as exc:
                state['status'] = 'FAILED'
                state['error'] = str(exc)
                state['active_database'] = active_version()
                log_line(f'\nFAILED at {state["stage"]}: {exc}', log_handle)
                return 1
            finally:
                state['finished_at_utc'] = now()
                state['duration_seconds'] = round((datetime.now(timezone.utc) - started_dt).total_seconds(), 2)
                try:
                    write_status(state)
                except OSError as exc:
                    log_line(f'WARNING: could not persist pipeline status: {exc}', log_handle)
                try:
                    append_run_history(state)
                except OSError as exc:
                    log_line(f'WARNING: could not persist execution history: {exc}', log_handle)
    finally:
        # Only the process that acquired the lock reaches this cleanup.
        LOCK.unlink(missing_ok=True)


if __name__ == '__main__':
    sys.exit(main())
