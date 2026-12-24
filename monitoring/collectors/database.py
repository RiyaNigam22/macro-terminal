from pathlib import Path

REQUIRED = ('silver.stg_world_bank_indicators','gold.fct_gdp_anomalies','gold.fct_gdp_cagr_volatility')

def pointer_target(pointer: Path, data_dir: Path):
    try:
        name = pointer.read_text(encoding='utf-8').strip()
        if not name or Path(name).name != name or not name.startswith('macroeconomic_data_') or not name.endswith('.duckdb'):
            return None, 'invalid active database pointer'
        base = data_dir.resolve()
        target = (base / name).resolve()
        if target.parent != base:
            return None, 'unsafe database pointer'
        if not target.is_file():
            return None, 'active database missing'
        return target, None
    except (OSError,UnicodeError):
        return None, 'active database pointer unavailable'

def inspect_database(target: Path | None):
    if target is None:
        return {'status':'CRITICAL','tables':{},'message':'active database unavailable'}
    try:
        import duckdb
        with duckdb.connect(str(target),read_only=True) as con:
            counts={}
            for table in REQUIRED:
                # names are compile-time constants, not user input
                try: counts[table]=con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                except duckdb.Error: counts[table]=None
        good=all(isinstance(n,int) and n>0 for n in counts.values())
        return {'status':'HEALTHY' if good else 'CRITICAL','tables':counts,
                'message':'required tables validated' if good else 'required tables missing or empty'}
    except (ImportError,Exception):
        return {'status':'UNKNOWN','tables':{},'message':'read-only database inspection unavailable'}
