"""Build the tables in sql/models from the raw events, check them, export them."""

from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "sql" / "models"
MARTS = ROOT / "data" / "marts"
EXPORTS = {
    "sessions": "SELECT * FROM sessions ORDER BY session_id",
    "orders": "SELECT * EXCLUDE (ga_session_id) FROM orders ORDER BY order_id",
    "users": "SELECT * EXCLUDE (user_pseudo_id) FROM users ORDER BY user_id",
    "tracking_health": "SELECT * FROM tracking_health ORDER BY event_date",
}

# Each query must return 0. A failure stops the build before anything is exported.
CHECKS = {
    "no events were lost or duplicated into sessions": """
        SELECT abs((SELECT count(DISTINCT (user_pseudo_id, ga_session_id)) FROM events)
                 - (SELECT count(*) FROM sessions))""",
    "every order belongs to a session that purchased": """
        SELECT count(*) FROM orders o
        WHERE NOT EXISTS (SELECT 1 FROM sessions s WHERE s.user_id = o.user_id AND s.purchased)""",
    "every purchasing user has an order": """
        SELECT count(*) FROM (SELECT DISTINCT user_id FROM sessions WHERE purchased
                              EXCEPT SELECT user_id FROM orders)""",
    "one row per user": "SELECT count(*) - count(DISTINCT user_pseudo_id) FROM users",
    "no missing or negative revenue": "SELECT count(*) FROM orders WHERE revenue IS NULL OR revenue < 0",
}


def build_models(con: duckdb.DuckDBPyConnection, store_csv: Path) -> None:
    con.execute("SET VARIABLE store_csv = ?", [str(store_csv)])
    for path in sorted(MODELS.glob("*.sql")):
        con.execute(path.read_text())


def run_checks(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Return the names of the checks that failed."""
    return [name for name, sql in CHECKS.items() if con.execute(sql).fetchone()[0] != 0]


def export(con: duckdb.DuckDBPyConnection, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, query in EXPORTS.items():
        con.execute(f"COPY ({query}) TO '{folder / name}.parquet' (FORMAT parquet, COMPRESSION zstd)")


def main() -> None:
    con = duckdb.connect()
    build_models(con, ROOT / "data" / "raw" / "store_events.csv")
    failed = run_checks(con)
    if failed:
        raise SystemExit("Data checks failed: " + "; ".join(failed))
    export(con, MARTS)
    for name in ("events", *EXPORTS):
        rows = con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        print(f"{name:16} {rows:>10,} rows")
    print(f"{len(CHECKS)} data checks passed")


if __name__ == "__main__":
    main()
