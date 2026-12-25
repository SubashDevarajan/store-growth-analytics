"""Checks around model-written SQL: before it runs, while it runs, and on the answer.

The model is never trusted with safety. Three layers protect the data:
  1. check_sql    the query must be one SELECT over the allowed tables
  2. lock         the database itself cannot read files, reach the network or change settings
  3. run          a time limit and a row limit
Then review() looks for answers that ran fine but may still mislead.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

import duckdb
import pandas as pd
import sqlglot
from sqlglot import exp

from pipeline.store import TABLES

ROW_LIMIT = 1000
TIME_LIMIT_SECONDS = 10


class UnsafeQuery(ValueError):
    """The query is not allowed to run."""


@dataclass(frozen=True)
class QueryResult:
    rows: pd.DataFrame
    truncated: bool


def check_sql(sql: str) -> exp.Query:
    """Return the parsed query, or raise UnsafeQuery."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.SqlglotError as error:
        raise UnsafeQuery(f"This is not valid SQL: {error}") from error
    if len(statements) != 1:
        raise UnsafeQuery("Only one statement is allowed.")
    query = statements[0]
    if not isinstance(query, exp.Query):
        raise UnsafeQuery("Only SELECT queries are allowed.")

    if query.find(exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Into):
        raise UnsafeQuery("The query must not change data.")

    cte_names = {cte.alias_or_name.lower() for cte in query.find_all(exp.CTE)}
    for table in query.find_all(exp.Table):
        name = table.name.lower()
        # read_csv(...) and friends parse as a table whose inner part is a function.
        if not isinstance(table.this, exp.Identifier) or table.db or table.catalog:
            raise UnsafeQuery(f"Not an allowed table: {table.sql(dialect='duckdb')}")
        if name not in TABLES and name not in cte_names:
            raise UnsafeQuery(f"Unknown table: {name}. Allowed: {', '.join(TABLES)}.")
    return query


def lock(con: duckdb.DuckDBPyConnection) -> None:
    """Close the database to files, network and settings. This cannot be undone."""
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")


def run(con: duckdb.DuckDBPyConnection, sql: str) -> QueryResult:
    """Check the query, then run it with a time limit and a row limit."""
    check_sql(sql)
    cursor = con.cursor()
    timer = threading.Timer(TIME_LIMIT_SECONDS, cursor.interrupt)
    timer.start()
    try:
        cursor.execute(sql)
        columns = [column[0] for column in cursor.description]
        rows = cursor.fetchmany(ROW_LIMIT + 1)
    except duckdb.InterruptException as error:
        raise TimeoutError(f"The query took longer than {TIME_LIMIT_SECONDS} seconds.") from error
    finally:
        timer.cancel()
        cursor.close()
    frame = pd.DataFrame(rows[:ROW_LIMIT], columns=columns)
    return QueryResult(frame, truncated=len(rows) > ROW_LIMIT)


def review(sql: str, result: QueryResult) -> list[str]:
    """Warnings a careful analyst would add to this answer."""
    columns = {column.name.lower() for column in check_sql(sql).find_all(exp.Column)}
    warnings = []
    if "revenue" in columns and "revenue_reliable" not in columns:
        warnings.append(
            "Revenue was not recorded properly after 25 Jan 2021. Totals that include those days are too low."
        )
    if "added_to_cart" in columns and "cart_tracked" not in columns:
        warnings.append(
            "Add-to-cart was not recorded properly before 26 Nov 2020. "
            "Cart numbers that include those days are too low."
        )
    for name in result.rows.columns:
        values = result.rows[name].dropna()
        if "rate" in name.lower() and len(values) and (values >= 1).all():
            warnings.append(f"{name} is 100% or more. The query probably filters out the other cases.")
    if result.truncated:
        warnings.append(f"Only the first {ROW_LIMIT:,} rows are shown.")
    if result.rows.empty:
        warnings.append("The query returned no rows. Check the filters before reading this as zero.")
    elif result.rows.isna().all(axis=None):
        warnings.append("The query returned only empty values.")
    return warnings
