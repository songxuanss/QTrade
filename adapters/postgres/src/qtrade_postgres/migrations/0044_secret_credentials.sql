-- Workspace credential vault: only encrypted envelopes and masked hints are
-- persisted. Versions increment on rotation; audit events carry the history.
CREATE TABLE secret_credential (
    workspace_id uuid NOT NULL,
    secret_id uuid NOT NULL,
    name text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('collector_token','mairui_licence','smtp_password','webhook_secret','generic')),
    version integer NOT NULL CHECK (version >= 1),
    hint text NOT NULL,
    envelope bytea NOT NULL,
    key_id text NOT NULL,
    created_by uuid NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    last_test_status text CHECK (last_test_status IN ('passed','failed','unavailable')),
    last_test_at timestamptz,
    last_test_detail text,
    PRIMARY KEY (workspace_id, secret_id)
);
