-- One row per visitor.
-- is_new = we saw the first_visit event. Visitors without it were already
-- known before the data starts, so they must stay out of retention cohorts.
CREATE OR REPLACE TABLE users AS
SELECT
    row_number() OVER (ORDER BY user_pseudo_id)::INTEGER          AS user_id,
    user_pseudo_id,
    min(event_date)                                              AS first_seen_date,
    count(*) FILTER (WHERE event_name = 'first_visit') > 0       AS is_new,
    -- The source changes between events for some visitors: keep the earliest.
    CASE
        WHEN arg_min(traffic_medium, event_at) = 'organic'  THEN 'Organic search'
        WHEN arg_min(traffic_medium, event_at) = 'cpc'      THEN 'Paid search'
        WHEN arg_min(traffic_medium, event_at) = 'referral' THEN 'Referral'
        WHEN arg_min(traffic_medium, event_at) = '(none)'   THEN 'Direct'
        ELSE 'Unknown'
    END                                                          AS first_channel
FROM events
GROUP BY user_pseudo_id;
