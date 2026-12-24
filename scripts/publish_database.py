"""Publish a validated, closed staging DuckDB file without replacing an open DB."""
from __future__ import annotations

import argparse
import os
import shutil
import uuid
from pathlib import Path

import duckdb


def publish(staging: Path, data_dir: Path) -> Path:
    staging = staging.resolve()
    data_dir = data_dir.resolve()
    if not staging.is_file():
        raise FileNotFoundError(staging)
    if staging.parent != data_dir:
        raise ValueError("Staging database must be inside the data directory")
    version = data_dir / f"macroeconomic_data_{uuid.uuid4().hex}.duckdb"
    pointer = data_dir / "active_database.txt"
    temp_pointer = data_dir / f".active_database_{uuid.uuid4().hex}.tmp"
    try:
        # Copy only after ETL/dbt have exited and all staging writers have closed.
        shutil.copy2(staging, version)
        with duckdb.connect(str(version), read_only=True) as con:
            tables = [
                "gold.fct_gdp_anomalies",
                "silver.stg_world_bank_indicators",
            ]
            for table in tables:
                count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                if count <= 0:
                    raise ValueError(f"Empty required table: {table}")
                print(f"Validated {table}: {count:,} rows")
        temp_pointer.write_text(version.name + "\n", encoding="utf-8")
        os.replace(temp_pointer, pointer)
        print(f"Published: {version.name}")
        return version
    except Exception:
        temp_pointer.unlink(missing_ok=True)
        version.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    args = parser.parse_args()
    publish(args.data_dir / "macroeconomic_data_staging.duckdb", args.data_dir)
