"""Build the tables from a tiny hand-made file where the right answer is known."""

import csv

import duckdb
import pytest

from pipeline.build import build_models, run_checks

COLUMNS = [
    "event_date", "event_timestamp", "event_name", "user_pseudo_id", "ga_session_id",
    "ga_session_number", "device_category", "country", "traffic_source", "traffic_medium",
    "ecom_transaction_id", "ecom_revenue_usd",
]  # fmt: skip


def event(day, second, name, user, session="s1", number=1, order="", revenue="", medium="organic"):
    timestamp = 1_606_800_000_000_000 + second * 1_000_000
    return [day, timestamp, name, user, session, number, "mobile", "India", "google", medium, order, revenue]


@pytest.fixture
def con(tmp_path):
    rows = [
        event("20201201", 1, "first_visit", "ana"),
        event("20201201", 2, "view_item", "ana"),
        event("20201201", 3, "purchase", "ana", order="T1", revenue="20"),
        event("20201201", 4, "purchase", "ana", order="T1", revenue="20"),  # fired twice
        COLUMNS,  # header line in the middle of the file
        event("20201201", 5, "page_view", "bob", number=3, medium="cpc"),  # known before the data starts
        event("20201201", 6, "purchase", "bob", number=3, order="T1", revenue="35"),  # same id as ana
        event("20201202", 7, "purchase", "cat", order="(not set)", revenue="10"),
        event("20201202", 8, "purchase", "cat", order="(not set)", revenue="10"),  # fired twice, no id
        event("20210128", 9, "purchase", "dev", order="T9", revenue="0"),
        event("20201115", 10, "page_view", "eve", medium="(none)"),
        event("20201201", 11, "page_view", "eve", session="s2", number=2, medium="referral"),
    ]
    path = tmp_path / "events.csv"
    with path.open("w", newline="") as f:
        csv.writer(f).writerows([COLUMNS, *rows])
    connection = duckdb.connect()
    build_models(connection, path)
    return connection


def fetch(con, sql):
    return con.execute(sql).fetchall()


def test_header_lines_are_removed(con):
    assert fetch(con, "SELECT count(*) FROM events") == [(11,)]


def test_repeated_purchase_events_count_once(con):
    sql = "SELECT user_pseudo_id, revenue FROM orders JOIN users USING (user_id) ORDER BY 1"
    assert fetch(con, sql) == [("ana", 20), ("bob", 35), ("cat", 10), ("dev", 0)]


def test_revenue_after_25_january_is_marked_unreliable(con):
    sql = "SELECT user_pseudo_id FROM orders JOIN users USING (user_id) WHERE NOT revenue_reliable"
    assert fetch(con, sql) == [("dev",)]


def test_only_visitors_with_a_first_visit_are_new(con):
    assert fetch(con, "SELECT user_pseudo_id FROM users WHERE is_new") == [("ana",)]


def test_channel_is_the_first_one_seen(con):
    sql = "SELECT first_channel FROM users WHERE user_pseudo_id = 'eve'"
    assert fetch(con, sql) == [("Direct",)]


def test_session_flags(con):
    sql = """SELECT viewed_product, added_to_cart, purchased, visitor_type FROM sessions
             JOIN users USING (user_id) WHERE user_pseudo_id = 'ana'"""
    assert fetch(con, sql) == [(True, False, True, "New")]


def test_cart_tracking_flag_follows_the_date(con):
    sql = "SELECT cart_tracked FROM sessions ORDER BY session_date LIMIT 1"
    assert fetch(con, sql) == [(False,)]


def test_data_checks_pass_and_catch_a_problem(con):
    assert run_checks(con) == []
    con.execute("UPDATE orders SET revenue = -1 WHERE revenue = 35")
    assert run_checks(con) == ["no missing or negative revenue"]
