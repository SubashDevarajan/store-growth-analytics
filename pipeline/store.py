"""Open the exported tables in memory. Used by the dashboard and the assistant."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TABLES = ("sessions", "orders", "users", "tracking_health")


def connect(marts: Path = ROOT / "data" / "marts") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for table in TABLES:
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_parquet('{marts / table}.parquet')")
    return con


def analysis(con: duckdb.DuckDBPyConnection, name: str, **filters: str | None) -> pd.DataFrame:
    """Run one of the queries in sql/analysis. Only funnel.sql takes filters."""
    cursor = con.cursor()
    for key, value in filters.items():
        cursor.execute(f"SET VARIABLE {key} = ?", [value])
    return cursor.execute((ROOT / "sql" / "analysis" / f"{name}.sql").read_text()).df()
