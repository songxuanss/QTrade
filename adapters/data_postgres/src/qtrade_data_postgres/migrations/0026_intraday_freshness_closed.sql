-- Closed-market terminal state: a snapshot may be 'closed' when the archived
-- bars already cover the latest session close (healthy, not an incident).
ALTER TABLE qtrade_data.intraday_freshness_snapshot
    DROP CONSTRAINT IF EXISTS intraday_freshness_snapshot_status_check;
ALTER TABLE qtrade_data.intraday_freshness_snapshot ADD CONSTRAINT intraday_freshness_snapshot_status_check
    CHECK (status = ANY (ARRAY['current'::text, 'late'::text, 'closed'::text, 'unknown'::text]));
