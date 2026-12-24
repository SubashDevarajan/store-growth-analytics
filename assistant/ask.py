"""Turn a question in plain English into SQL, run it safely, and show how it was done."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import duckdb
import ollama
import pandas as pd
from pydantic import BaseModel, Field, ValidationError

from assistant import guard

MODEL = os.environ.get("ASSISTANT_MODEL", "qwen2.5-coder:7b")
MAX_ATTEMPTS = 2

SYSTEM = """\
You write DuckDB SQL for analysts at an online store. The data covers visits to the \
Google Merchandise Store from 2020-11-01 to 2021-01-31. There is no data after that.

{schema}

Definitions
- Conversion rate = visits with purchased = true / all visits.
- Average order value = sum(revenue) / count of orders.
- sessions.visitor_type describes the visit: 'New' is the visitor's first visit ever.
- users.is_new is false for visitors who already knew the store before the data starts. \
Exclude them when you measure retention.
- users.first_channel is how the visitor first arrived, not how each visit arrived.

Known data problems
- Revenue was not recorded properly after 2021-01-25. Filter revenue on revenue_reliable.
- Add-to-cart was not recorded properly before 2020-11-26. Filter cart questions on cart_tracked.

Rules
- Write one SELECT statement. Use only the tables above.
- Return rates as fractions between 0 and 1.
- Return only the columns the question needs, with clear names.
- If the tables cannot answer the question, set answerable to false, leave sql empty and \
say what is missing. Do not answer a different question instead.
"""


class Draft(BaseModel):
    answerable: bool
    sql: str = Field(description="The query, or an empty string if not answerable.")
    explanation: str = Field(description="One or two plain sentences on what the query measures.")
    assumptions: list[str] = Field(description="Choices made where the question was unclear.")


@dataclass
class Answer:
    question: str
    explanation: str
    sql: str = ""
    rows: pd.DataFrame | None = None
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class AssistantError(RuntimeError):
    """The assistant could not produce an answer."""


def describe_schema(con: duckdb.DuckDBPyConnection) -> str:
    """List every table and column, with the values of the short text columns."""
    lines = []
    for table in guard.TABLES:
        lines.append(f"Table {table}")
        for name, dtype, *_ in con.execute(f"DESCRIBE {table}").fetchall():
            note = ""
            if dtype == "VARCHAR":
                values = con.execute(f"SELECT DISTINCT {name} FROM {table} ORDER BY 1 LIMIT 11").fetchall()
                shown = ", ".join(repr(v) for (v,) in values[:10])
                note = f" values: {shown}" if len(values) <= 10 else " for example 'India'"
            lines.append(f"  {name} {dtype}{note}")
    return "\n".join(lines)


def draft_sql(client: ollama.Client, system: str, messages: list[dict]) -> Draft:
    try:
        response = client.chat(
            model=MODEL,
            messages=[{"role": "system", "content": system}, *messages],
            format=Draft.model_json_schema(),
            options={"temperature": 0, "num_ctx": 8192},
        )
    except ConnectionError as error:
        raise AssistantError("Ollama is not running. Start it and try again.") from error
    except ollama.ResponseError as error:
        raise AssistantError(f"The model could not answer: {error.error}") from error
    try:
        return Draft.model_validate_json(response.message.content or "")
    except ValidationError as error:
        raise AssistantError("The model's reply was cut off or malformed. Try again.") from error


def ask(question: str, con: duckdb.DuckDBPyConnection, client: ollama.Client) -> Answer:
    """Answer one question. A query that fails gets one chance to be corrected."""
    system = SYSTEM.format(schema=describe_schema(con))
    messages = [{"role": "user", "content": question}]
    problem = ""
    for _ in range(MAX_ATTEMPTS):
        draft = draft_sql(client, system, messages)
        if not draft.answerable:
            return Answer(question, draft.explanation, assumptions=draft.assumptions)
        try:
            result = guard.run(con, draft.sql)
        except (guard.UnsafeQuery, duckdb.Error, TimeoutError) as error:
            problem = str(error)
            messages = [
                {
                    "role": "user",
                    "content": (
                        f"{question}\n\nAn earlier attempt failed.\nSQL: {draft.sql}\n"
                        f"Problem: {problem}\nWrite a corrected query."
                    ),
                }
            ]
            continue
        return Answer(
            question,
            draft.explanation,
            sql=draft.sql,
            rows=result.rows,
            assumptions=draft.assumptions,
            warnings=guard.review(draft.sql, result),
        )
    raise AssistantError(f"No working query after {MAX_ATTEMPTS} attempts. Last problem: {problem}")
