-- 1. Event volume and user reach by feature.
SELECT
    feature,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_id) AS unique_users,
    ROUND(1.0 * COUNT(*) / NULLIF(COUNT(DISTINCT user_id), 0), 2) AS events_per_user
FROM events
GROUP BY feature
ORDER BY unique_users DESC;

-- 2. Daily query-active users (DAU) and query volume.
SELECT
    DATE(event_timestamp) AS activity_date,
    COUNT(DISTINCT user_id) AS dau,
    COUNT(*) AS query_count
FROM events
WHERE event_name = 'query_submitted'
GROUP BY DATE(event_timestamp)
ORDER BY activity_date;

-- 3. Answer reliability and latency by application version.
SELECT
    app_version,
    COUNT(*) AS generated_answers,
    ROUND(AVG(success) * 100.0, 2) AS success_rate_pct,
    ROUND(AVG(duration_ms) / 1000.0, 2) AS average_latency_seconds
FROM events
WHERE event_name = 'answer_generated'
GROUP BY app_version
ORDER BY generated_answers DESC;

-- 4. Activation within seven days by acquisition channel.
WITH signup_users AS (
    SELECT user_id, signup_date, acquisition_channel
    FROM users
), activation AS (
    SELECT
        u.user_id,
        u.acquisition_channel,
        MAX(CASE
            WHEN e.event_name = 'query_submitted'
             AND e.event_timestamp >= u.signup_date
             AND e.event_timestamp < DATETIME(u.signup_date, '+7 days')
            THEN 1 ELSE 0 END) AS activated_7d
    FROM signup_users u
    LEFT JOIN events e ON e.user_id = u.user_id
    WHERE DATE(u.signup_date) <= DATE('now', '-7 days')
    GROUP BY u.user_id, u.acquisition_channel
)
SELECT
    acquisition_channel,
    COUNT(*) AS eligible_signups,
    SUM(activated_7d) AS activated_users,
    ROUND(100.0 * AVG(activated_7d), 2) AS activation_rate_pct
FROM activation
GROUP BY acquisition_channel
ORDER BY activation_rate_pct DESC;

-- 5. Product errors by feature and application version.
SELECT
    feature,
    app_version,
    COUNT(*) AS error_events,
    COUNT(DISTINCT user_id) AS affected_users
FROM events
WHERE event_name = 'error_occurred' OR success = 0
GROUP BY feature, app_version
ORDER BY error_events DESC;

-- 6. Inspect actions emitted by the interactive product sandbox.
SELECT
    e.user_id,
    u.plan,
    u.device,
    e.event_timestamp,
    e.event_name,
    e.feature,
    e.duration_ms,
    e.success,
    e.properties_json
FROM events e
JOIN users u ON u.user_id = e.user_id
WHERE e.user_id LIKE 'LIVE-%'
ORDER BY e.event_timestamp DESC;
