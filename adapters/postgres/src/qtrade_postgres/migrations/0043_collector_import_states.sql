-- Intraday import chain adds explicit pending (finalized awaiting import) and
-- provisional (intraday observation, never imported) states.
ALTER TABLE collector_import DROP CONSTRAINT collector_import_state_check;
ALTER TABLE collector_import ADD CONSTRAINT collector_import_state_check
    CHECK (state IN ('waiting','pending','provisional','failed','visible'));