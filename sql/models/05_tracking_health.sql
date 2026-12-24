-- Daily counts that show when tracking was broken.
CREATE OR REPLACE TABLE tracking_health AS
SELECT
    event_date,
    count(DISTINCT (user_pseudo_id, ga_session_id))                             AS sessions,
    count(*) FILTER (WHERE event_name = 'add_to_cart')                          AS add_to_cart_events,
    count(*) FILTER (WHERE event_name = 'begin_checkout')                       AS begin_checkout_events,
    count(*) FILTER (WHERE event_name = 'purchase')                             AS purchase_events,
    count(*) FILTER (WHERE event_name = 'purchase' AND coalesce(revenue, 0) = 0) AS zero_revenue_purchases
FROM events
GROUP BY event_date
ORDER BY event_date;
