-- Why was January revenue lower than December?
-- revenue = visits x orders per visit x revenue per order
-- The log-mean method splits the change into those three parts exactly, with
-- nothing left over. Both periods are 1st to 25th, inside the reliable dates.
WITH periods AS (
    SELECT * FROM (VALUES
        ('December', DATE '2020-12-01', DATE '2020-12-25'),
        ('January',  DATE '2021-01-01', DATE '2021-01-25')
    ) AS t(period, start_date, end_date)
),
totals AS (
    SELECT
        p.period,
        (SELECT count(*) FROM sessions
          WHERE session_date BETWEEN p.start_date AND p.end_date) AS visits,
        (SELECT count(*) FROM orders
          WHERE order_date BETWEEN p.start_date AND p.end_date)   AS orders,
        (SELECT sum(revenue) FROM orders
          WHERE order_date BETWEEN p.start_date AND p.end_date)   AS revenue
    FROM periods AS p
),
paired AS (
    SELECT
        d.visits AS v0, d.orders / d.visits AS c0, d.revenue / d.orders AS a0, d.revenue AS r0,
        j.visits AS v1, j.orders / j.visits AS c1, j.revenue / j.orders AS a1, j.revenue AS r1,
        (j.revenue - d.revenue) / ln(j.revenue / d.revenue) AS weight
    FROM totals AS d, totals AS j
    WHERE d.period = 'December' AND j.period = 'January'
)
SELECT unnest([
    {'driver': 'Visits',            'december': v0, 'january': v1, 'revenue_effect': weight * ln(v1 / v0)},
    {'driver': 'Orders per visit',  'december': c0, 'january': c1, 'revenue_effect': weight * ln(c1 / c0)},
    {'driver': 'Revenue per order', 'december': a0, 'january': a1, 'revenue_effect': weight * ln(a1 / a0)},
    {'driver': 'Revenue',           'december': r0, 'january': r1, 'revenue_effect': r1 - r0}
], recursive := true)
FROM paired;
