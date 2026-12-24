-- Where do visits drop out between arriving and buying?
-- A visit counts for a step if it reached that step OR any later one, because
-- some visits start with a cart filled earlier and never fire add_to_cart.
WITH reached AS (
    SELECT
        purchased                                                        AS s6,
        purchased OR added_payment                                       AS s5,
        purchased OR added_payment OR began_checkout                     AS s4,
        purchased OR added_payment OR began_checkout OR added_to_cart    AS s3,
        purchased OR added_payment OR began_checkout OR added_to_cart
            OR viewed_product                                            AS s2
    FROM sessions
    WHERE cart_tracked
      -- Optional filters. An unset variable is NULL, which means everyone.
      AND visitor_type = coalesce(getvariable('visitor_type'), visitor_type)
      AND device = coalesce(getvariable('device'), device)
),
steps AS (
    SELECT unnest([
        {'step_number': 1, 'step': 'Visited',          'visits': count(*)},
        {'step_number': 2, 'step': 'Viewed a product', 'visits': count(*) FILTER (WHERE s2)},
        {'step_number': 3, 'step': 'Added to cart',    'visits': count(*) FILTER (WHERE s3)},
        {'step_number': 4, 'step': 'Began checkout',   'visits': count(*) FILTER (WHERE s4)},
        {'step_number': 5, 'step': 'Added payment',    'visits': count(*) FILTER (WHERE s5)},
        {'step_number': 6, 'step': 'Purchased',        'visits': count(*) FILTER (WHERE s6)}
    ], recursive := true)
    FROM reached
)
SELECT
    step_number,
    step,
    visits,
    visits / lag(visits) OVER (ORDER BY step_number)         AS rate_from_previous,
    visits / first_value(visits) OVER (ORDER BY step_number) AS rate_from_start
FROM steps
ORDER BY step_number;
