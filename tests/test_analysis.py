"""Check the analysis queries on the real exported tables."""

import datetime as dt

import pytest

from pipeline.store import analysis, connect


@pytest.fixture(scope="module")
def con():
    return connect()


def test_funnel_never_grows_and_ends_at_real_purchases(con):
    visits = analysis(con, "funnel").visits.tolist()
    assert visits == sorted(visits, reverse=True)
    purchases = con.execute("SELECT count(*) FROM sessions WHERE purchased AND cart_tracked").fetchone()[0]
    assert visits[-1] == purchases


def test_funnel_filters_split_the_total(con):
    everyone = analysis(con, "funnel").visits
    parts = [analysis(con, "funnel", visitor_type=v).visits for v in ("New", "Returning")]
    assert (parts[0] + parts[1]).tolist() == everyone.tolist()


def test_every_visit_is_in_one_segment_per_dimension(con):
    total = con.execute("SELECT count(*) FROM sessions").fetchone()[0]
    by_dimension = analysis(con, "conversion_by_segment").groupby("dimension").visits.sum()
    assert set(by_dimension) == {total} and len(by_dimension) == 3


def test_revenue_drivers_add_up_exactly(con):
    drivers = analysis(con, "revenue_drivers").set_index("driver").revenue_effect
    assert drivers.drop("Revenue").sum() == pytest.approx(drivers["Revenue"])


def test_retention_starts_at_100_percent_and_has_no_unfinished_weeks(con):
    cells = analysis(con, "retention")
    assert (cells[cells.week_number == 0].retention_rate == 1).all()
    assert cells.retention_rate.between(0, 1).all()
    for row in cells.itertuples():
        last_day_needed = row.cohort_week.date() + dt.timedelta(days=6 + 7 * row.week_number + 6)
        assert last_day_needed <= dt.date(2021, 1, 31)


def test_retention_matches_a_direct_count(con):
    """Recount one cell a different way."""
    expected = con.execute("""
        SELECT count(*) FROM users u
        WHERE is_new AND first_seen_date BETWEEN '2020-11-09' AND '2020-11-15'
          AND EXISTS (SELECT 1 FROM sessions s WHERE s.user_id = u.user_id
                      AND s.session_date BETWEEN u.first_seen_date + 7 AND u.first_seen_date + 13)
    """).fetchone()[0]
    cells = analysis(con, "retention")
    cell = cells[(cells.cohort_week == "2020-11-09") & (cells.week_number == 1)]
    assert cell.active_users.item() == expected
