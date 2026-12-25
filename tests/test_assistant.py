from types import SimpleNamespace

import duckdb
import pandas as pd
import pytest

from assistant import guard
from assistant.ask import AssistantError, Draft, ask
from assistant.evaluate import load_questions, same_answer
from pipeline.store import connect


@pytest.fixture(scope="module")
def con():
    connection = connect()
    guard.lock(connection)
    return connection


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE orders",
        "DELETE FROM orders",
        "UPDATE orders SET revenue = 0",
        "INSERT INTO orders SELECT * FROM orders",
        "CREATE TABLE x AS SELECT 1",
        "COPY orders TO 'out.csv'",
        "ATTACH 'other.db'",
        "PRAGMA database_list",
        "SET lock_configuration = false",
        "SELECT 1; DROP TABLE orders",
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM read_text('/etc/passwd')",
        "SELECT * FROM '/etc/passwd'",
        "SELECT * FROM orders UNION ALL SELECT * FROM read_text('/etc/passwd')",
        "SELECT (SELECT content FROM read_text('/etc/passwd'))",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM duckdb_settings()",
        "SELECT * FROM customers",
        "this is not sql",
        "",
    ],
)
def test_unsafe_queries_are_refused(sql):
    with pytest.raises(guard.UnsafeQuery):
        guard.check_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT count(*) FROM orders",
        "WITH d AS (SELECT device FROM sessions) SELECT device, count(*) FROM d GROUP BY 1",
        "SELECT 1 FROM orders o JOIN users u USING (user_id)",
        "SELECT count(*) FROM orders UNION ALL SELECT count(*) FROM users",
    ],
)
def test_ordinary_queries_are_allowed(sql):
    guard.check_sql(sql)


def test_the_database_blocks_files_even_without_the_sql_check(con):
    with pytest.raises(duckdb.Error):
        con.cursor().execute("SELECT * FROM read_text('/etc/hostname')").fetchall()
    with pytest.raises(duckdb.Error):
        con.cursor().execute("SET enable_external_access = true")


def test_slow_queries_are_stopped(con, monkeypatch):
    monkeypatch.setattr(guard, "TIME_LIMIT_SECONDS", 0.3)
    with pytest.raises(TimeoutError):
        guard.run(con, "SELECT count(*) FROM sessions a, sessions b WHERE a.country || b.country LIKE '%zq%'")


def test_long_results_are_cut_with_a_warning(con):
    sql = "SELECT session_id FROM sessions"
    result = guard.run(con, sql)
    assert len(result.rows) == guard.ROW_LIMIT
    assert any("first 1,000 rows" in w for w in guard.review(sql, result))


@pytest.mark.parametrize(
    ("sql", "warns"),
    [
        ("SELECT sum(revenue) FROM orders", True),
        ("SELECT sum(revenue) FROM orders WHERE revenue_reliable", False),
        ("SELECT avg(added_to_cart::INT) FROM sessions", True),
        ("SELECT avg(added_to_cart::INT) FROM sessions WHERE cart_tracked", False),
        ("SELECT * FROM orders WHERE order_id < 0", True),
        ("SELECT count(*) FROM orders", False),
        ("SELECT avg(purchased::INT) AS conversion_rate FROM sessions WHERE purchased", True),
        ("SELECT avg(purchased::INT) AS conversion_rate FROM sessions", False),
    ],
)
def test_review_warns_about_known_data_problems(con, sql, warns):
    assert bool(guard.review(sql, guard.run(con, sql))) is warns


class FakeClient:
    """Replays prepared drafts in place of the model and records what was asked."""

    def __init__(self, *drafts):
        self.replies = [d if isinstance(d, str) else d.model_dump_json() for d in drafts]
        self.requests = []

    def chat(self, **request):
        self.requests.append(request)
        return SimpleNamespace(message=SimpleNamespace(content=self.replies.pop(0)))


def draft(sql, answerable=True):
    return Draft(answerable=answerable, sql=sql, explanation="", assumptions=[])


def test_ask_returns_rows_from_the_database(con):
    answer = ask("How many orders?", con, FakeClient(draft("SELECT count(*) FROM orders")))
    assert answer.rows.iloc[0, 0] == con.execute("SELECT count(*) FROM orders").fetchone()[0]


def test_ask_sends_a_failed_query_back_once(con):
    client = FakeClient(draft("SELECT nope FROM orders"), draft("SELECT count(*) FROM orders"))
    assert ask("How many orders?", con, client).rows is not None
    assert "nope" in client.requests[1]["messages"][1]["content"]


def test_ask_gives_up_after_two_bad_queries(con):
    with pytest.raises(AssistantError):
        ask("Clean up", con, FakeClient(draft("DROP TABLE orders"), draft("DROP TABLE orders")))


def test_ask_admits_when_the_data_cannot_answer(con):
    answer = ask("Profit margin?", con, FakeClient(draft("", answerable=False)))
    assert answer.rows is None and answer.sql == ""


def test_ask_rejects_a_reply_that_did_not_finish(con):
    with pytest.raises(AssistantError):
        ask("How many orders?", con, FakeClient('{"answerable": tr'))


def test_reference_answers_all_run(con):
    for item in load_questions():
        if item.get("answerable", True):
            result = guard.run(con, item["sql"])
            assert not result.rows.empty and not result.truncated, item["question"]


def test_same_answer_ignores_names_and_order_but_not_values():
    expected = pd.DataFrame({"device": ["mobile", "desktop"], "rate": [0.0139, 0.0132]})
    reordered = pd.DataFrame({"r": [0.0132, 0.0139], "d": ["desktop", "mobile"]})
    assert same_answer(expected, reordered)
    assert not same_answer(expected, reordered.assign(r=[0.0139, 0.0132]))
    assert not same_answer(expected, reordered.head(1))
