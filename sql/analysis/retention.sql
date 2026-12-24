-- Of the visitors who first came in a given week, how many came back?
-- Week n = days 7n to 7n+6 after the visitor's own first day.
-- A cell is shown only when every visitor in the cohort has lived through all
-- of week n. Without that rule recent cohorts look worse than they are.
WITH bounds AS (
    SELECT max(session_date) AS last_date FROM sessions
),
cohorts AS (
    SELECT
        user_id,
        first_seen_date,
        date_trunc('week', first_seen_date)::DATE AS cohort_week
    FROM users
    WHERE is_new
),
sizes AS (
    SELECT cohort_week, count(*) AS cohort_size
    FROM cohorts
    GROUP BY cohort_week
),
activity AS (
    SELECT DISTINCT
        c.cohort_week,
        c.user_id,
        (s.session_date - c.first_seen_date) // 7 AS week_number
    FROM cohorts AS c
    JOIN sessions AS s USING (user_id)
),
grid AS (
    SELECT z.cohort_week, z.cohort_size, w.week_number
    FROM sizes AS z
    CROSS JOIN (SELECT unnest(range(0, 9)) AS week_number) AS w
    CROSS JOIN bounds AS b
    WHERE z.cohort_week + (6 + 7 * w.week_number + 6)::INTEGER <= b.last_date
)
SELECT
    g.cohort_week,
    g.cohort_size,
    g.week_number,
    count(a.user_id)                 AS active_users,
    count(a.user_id) / g.cohort_size AS retention_rate
FROM grid AS g
LEFT JOIN activity AS a USING (cohort_week, week_number)
GROUP BY g.cohort_week, g.cohort_size, g.week_number
ORDER BY g.cohort_week, g.week_number;
