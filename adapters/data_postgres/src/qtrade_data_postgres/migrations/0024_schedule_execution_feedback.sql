-- A frozen plan revision can be disabled and re-enabled unchanged. Its control
-- epoch fences late failures without changing public drafts or old manifests.
ALTER TABLE qtrade_data.collection_schedule
    ADD COLUMN control_epoch bigint NOT NULL DEFAULT 0 CHECK (control_epoch >= 0);

CREATE TABLE qtrade_data.collection_schedule_execution (
    scope_id uuid NOT NULL,
    run_id uuid NOT NULL,
    schedule_id uuid NOT NULL,
    revision text NOT NULL CHECK (revision ~ '^[a-f0-9]{64}$'),
    control_epoch bigint NOT NULL CHECK (control_epoch >= 0),
    admitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(scope_id,run_id),
    FOREIGN KEY(scope_id,run_id) REFERENCES qtrade_data.collection_schedule_run(scope_id,run_id),
    FOREIGN KEY(scope_id,run_id) REFERENCES qtrade_data.collection_job(scope_id,job_id),
    FOREIGN KEY(scope_id,schedule_id)
        REFERENCES qtrade_data.collection_schedule(scope_id,schedule_id)
);
-- No backfill: an old job's activation cannot be reconstructed from current
-- control state. Old frozen jobs/outputs remain readable, without forged fences.
CREATE TRIGGER schedule_execution_no_change BEFORE UPDATE OR DELETE
    ON qtrade_data.collection_schedule_execution FOR EACH ROW
    EXECUTE FUNCTION qtrade_data.reject_schedule_run_change();
CREATE TRIGGER schedule_execution_no_truncate BEFORE TRUNCATE
    ON qtrade_data.collection_schedule_execution FOR EACH STATEMENT
    EXECUTE FUNCTION qtrade_data.reject_schedule_run_change();

CREATE FUNCTION qtrade_data.check_schedule_execution() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM qtrade_data.collection_schedule_run r
        JOIN qtrade_data.collection_schedule s USING(scope_id,schedule_id)
        JOIN qtrade_data.collection_schedule_dispatch d USING(scope_id,run_id)
        JOIN qtrade_data.collection_job j ON j.scope_id=r.scope_id AND j.job_id=r.run_id
        WHERE r.scope_id=NEW.scope_id AND r.run_id=NEW.run_id
          AND r.schedule_id=NEW.schedule_id AND r.revision=NEW.revision
          AND s.revision=NEW.revision AND s.control_epoch=NEW.control_epoch
          AND s.state='enabled' AND s.next_due_at=r.due_at
          AND d.payload->'dispatch'->'request'=j.request
    ) THEN
        RAISE EXCEPTION 'invalid schedule execution binding';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER schedule_execution_identity BEFORE INSERT
    ON qtrade_data.collection_schedule_execution FOR EACH ROW
    EXECUTE FUNCTION qtrade_data.check_schedule_execution();
