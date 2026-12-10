-- Feasibility only. Input contracts and the index-day definition are in README.md.
WITH cutoffs(days_before_index) AS (VALUES (1), (7), (30)),
available AS (
    SELECT f.*, c.days_before_index,
           ROW_NUMBER() OVER (
               PARTITION BY f.child_key, f.specimen_key, c.days_before_index
               ORDER BY f.available_day DESC, f.version DESC
           ) AS as_of_rank
    FROM panel_version AS f
    CROSS JOIN cutoffs AS c
    WHERE f.collection_day BETWEEN -90 AND -c.days_before_index
      AND f.available_day BETWEEN f.collection_day AND -c.days_before_index
),
usable AS (
    SELECT * FROM available
    WHERE as_of_rank = 1 AND status = 'final'
),
per_child AS (
    SELECT e.child_key, e.study_group, c.days_before_index,
           COUNT(DISTINCT p.collection_day) AS fbc_days,
           COUNT(DISTINCT CASE WHEN p.hb_ok = 1 AND p.wbc_ok = 1
                                AND p.anc_ok = 1 AND p.plt_ok = 1
                               THEN p.collection_day END) AS four_count_days
    FROM eligible_child AS e
    CROSS JOIN cutoffs AS c
    LEFT JOIN usable AS p ON p.child_key = e.child_key
                         AND p.days_before_index = c.days_before_index
    GROUP BY e.child_key, e.study_group, c.days_before_index
)
SELECT study_group, days_before_index, COUNT(*) AS eligible_children,
       SUM(CASE WHEN fbc_days > 0 THEN 1 ELSE 0 END) AS any_final_fbc,
       SUM(CASE WHEN four_count_days > 0 THEN 1 ELSE 0 END) AS complete_once,
       SUM(CASE WHEN four_count_days > 1 THEN 1 ELSE 0 END) AS complete_serial
FROM per_child
GROUP BY study_group, days_before_index
ORDER BY study_group, days_before_index;
