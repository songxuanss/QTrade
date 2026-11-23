-- Rejections are independent of parsed RAW and publications. The receipt must
-- already be durable; no fabricated body, count, or public secret fields.
CREATE TABLE qtrade_data.research_response_failure (
    scope_id uuid NOT NULL,
    request_id uuid NOT NULL,
    failure_id uuid NOT NULL,
    receipt_id uuid NOT NULL,
    failed_at timestamptz NOT NULL,
    payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    payload jsonb NOT NULL,
    PRIMARY KEY(scope_id,failure_id),
    FOREIGN KEY(scope_id,request_id) REFERENCES qtrade_data.research_run(scope_id,request_id),
    FOREIGN KEY(scope_id,receipt_id) REFERENCES qtrade_data.research_response_receipt(scope_id,receipt_id),
    CHECK (payload->>'failure_id' IS NOT DISTINCT FROM failure_id::text),
    CHECK ((payload->>'failed_at')::timestamptz IS NOT DISTINCT FROM failed_at),
    CHECK (payload->'receipt'->>'scope_id' IS NOT DISTINCT FROM scope_id::text),
    CHECK (payload->'receipt'->>'request_id' IS NOT DISTINCT FROM request_id::text),
    CHECK (payload->'receipt'->>'receipt_id' IS NOT DISTINCT FROM receipt_id::text)
);
CREATE INDEX research_response_failure_page ON qtrade_data.research_response_failure
    (scope_id,request_id,failed_at DESC,failure_id DESC);
CREATE TRIGGER research_response_failure_immutable BEFORE UPDATE OR DELETE
ON qtrade_data.research_response_failure FOR EACH ROW
EXECUTE FUNCTION qtrade_data.reject_research_evidence_mutation();
CREATE TRIGGER research_response_failure_no_truncate BEFORE TRUNCATE
ON qtrade_data.research_response_failure FOR EACH STATEMENT
EXECUTE FUNCTION qtrade_data.reject_research_evidence_mutation();

CREATE FUNCTION qtrade_data.check_research_response_failure_receipt() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE original jsonb;
BEGIN
    SELECT payload INTO original FROM qtrade_data.research_response_receipt
    WHERE scope_id=NEW.scope_id AND request_id=NEW.request_id AND receipt_id=NEW.receipt_id;
    IF original IS NULL OR NEW.payload->'receipt' IS DISTINCT FROM original THEN
        RAISE EXCEPTION 'research rejection receipt mismatch' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER research_response_failure_receipt BEFORE INSERT
ON qtrade_data.research_response_failure FOR EACH ROW
EXECUTE FUNCTION qtrade_data.check_research_response_failure_receipt();
