-- Planned maintenance windows: new alerts are silenced until end_at.
CREATE TABLE maintenance_window (
    workspace_id uuid NOT NULL,
    window_id uuid NOT NULL PRIMARY KEY,
    name text NOT NULL,
    reason text NOT NULL,
    start_at timestamptz NOT NULL,
    end_at timestamptz NOT NULL,
    enabled boolean NOT NULL,
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL,
    CHECK (start_at < end_at),
    CHECK ((end_at - start_at) <= interval '30 days')
);
CREATE INDEX maintenance_window_active
    ON maintenance_window (workspace_id, enabled, start_at, end_at);
