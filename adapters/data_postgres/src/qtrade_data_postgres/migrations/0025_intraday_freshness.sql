-- Intraday freshness snapshots and incident notices, parallel to daily
-- freshness. Payloads carry the full contract; identity columns fence scope.
CREATE TABLE qtrade_data.intraday_freshness_snapshot (
    scope_id uuid NOT NULL,
    key_sha256 text NOT NULL CHECK(key_sha256 ~ '^[a-f0-9]{64}$'),
    instrument_id text NOT NULL,
    granularity text NOT NULL CHECK(granularity IN ('1m','5m','15m','30m','1h')),
    status text NOT NULL CHECK(status IN ('current','late','unknown')),
    checked_at timestamptz NOT NULL,
    payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
    PRIMARY KEY(scope_id,key_sha256),
    CHECK((payload->'schema_version'='1'::jsonb
        AND payload->>'scope_id'=scope_id::text
        AND payload->'key'->>'scope_id'=scope_id::text
        AND payload->>'status'=status
        AND (payload->>'checked_at')::timestamptz=checked_at) IS TRUE)
);
CREATE TABLE qtrade_data.intraday_freshness_episode (
    scope_id uuid NOT NULL,
    key_sha256 text NOT NULL,
    opened_at timestamptz NOT NULL,
    PRIMARY KEY(scope_id,key_sha256),
    FOREIGN KEY(scope_id,key_sha256)
        REFERENCES qtrade_data.intraday_freshness_snapshot(scope_id,key_sha256)
);
CREATE TABLE qtrade_data.intraday_freshness_notice (
    scope_id uuid NOT NULL,
    notice_id uuid NOT NULL,
    episode_id uuid NOT NULL,
    kind text NOT NULL CHECK(kind IN ('opened','recovered')),
    occurred_at timestamptz NOT NULL,
    payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
    acked boolean NOT NULL DEFAULT false,
    lease_consumer text,
    lease_token uuid,
    lease_expires_at timestamptz,
    PRIMARY KEY(scope_id,notice_id),
    CHECK((lease_token IS NULL)=(lease_expires_at IS NULL)),
    CHECK((lease_consumer IS NULL)=(lease_token IS NULL)),
    CHECK((payload->'schema_version'='1'::jsonb
        AND payload->>'scope_id'=scope_id::text
        AND payload->>'notice_id'=notice_id::text
        AND payload->>'episode_id'=episode_id::text
        AND payload->>'kind'=kind
        AND (payload->>'occurred_at')::timestamptz=occurred_at) IS TRUE)
);
CREATE INDEX intraday_freshness_notice_pending
    ON qtrade_data.intraday_freshness_notice (occurred_at,scope_id,notice_id)
    WHERE NOT acked;