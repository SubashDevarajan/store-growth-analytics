-- One row per visit, with a flag for each funnel step.
-- add_to_cart was not recorded properly before 26 Nov 2020.
-- cart_tracked marks the sessions where the cart step can be trusted.
CREATE OR REPLACE TABLE sessions AS
WITH flags AS (
    SELECT
        user_pseudo_id,
        ga_session_id,
        min(event_date)                          AS session_date,
        min(session_number)                      AS session_number,
        arg_min(device, event_at)                AS device,
        arg_min(country, event_at)               AS country,
        bool_or(event_name = 'view_item')        AS viewed_product,
        bool_or(event_name = 'add_to_cart')      AS added_to_cart,
        bool_or(event_name = 'begin_checkout')   AS began_checkout,
        bool_or(event_name = 'add_payment_info') AS added_payment,
        bool_or(event_name = 'purchase')         AS purchased
    FROM events
    GROUP BY user_pseudo_id, ga_session_id
)
SELECT
    row_number() OVER (ORDER BY f.session_date, u.user_id, f.ga_session_id)::INTEGER AS session_id,
    u.user_id,
    f.session_date,
    CASE WHEN f.session_number = 1 THEN 'New' ELSE 'Returning' END AS visitor_type,
    f.device,
    f.country,
    u.first_channel,
    f.viewed_product,
    f.added_to_cart,
    f.began_checkout,
    f.added_payment,
    f.purchased,
    f.session_date >= DATE '2020-11-26' AS cart_tracked
FROM flags AS f
JOIN users AS u USING (user_pseudo_id);
