-- One row per real order.
-- The purchase event can fire more than once for the same order:
--   * with a transaction id: one order per visitor + id (ids alone are not
--     unique, because a few are shared by two different visitors)
--   * without a usable id: one order per visitor + session + amount
-- From 26 Jan 2021 most purchases arrive with 0 revenue, so revenue after
-- 25 Jan is not usable. revenue_reliable marks the rows that are safe to sum.
CREATE OR REPLACE TABLE orders AS
WITH purchases AS (
    SELECT
        *,
        CASE
            WHEN transaction_id IS NULL OR transaction_id = '(not set)'
                THEN concat_ws('|', 'no-id', ga_session_id, revenue)
            ELSE transaction_id
        END AS order_key
    FROM events
    WHERE event_name = 'purchase'
),
ranked AS (
    SELECT
        *,
        row_number() OVER (
            PARTITION BY user_pseudo_id, order_key
            ORDER BY event_at
        ) AS copy_number
    FROM purchases
)
SELECT
    row_number() OVER (ORDER BY r.event_at, u.user_id, r.order_key)::INTEGER AS order_id,
    u.user_id,
    r.ga_session_id,
    r.event_date                        AS order_date,
    r.revenue,
    r.event_date <= DATE '2021-01-25'   AS revenue_reliable
FROM ranked AS r
JOIN users AS u USING (user_pseudo_id)
WHERE r.copy_number = 1;
