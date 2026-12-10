-- risk_index precision: domain scores are Decimal; INTEGER columns lost
-- the fractional part on persistence. Idempotent and additive-safe:
-- re-running on an already-NUMERIC column is a no-op, and missing
-- tables (fresh managed DB before bootstrap) are skipped.
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'snapshots' AND column_name = 'risk_index'
      AND data_type <> 'numeric'
  ) THEN
    ALTER TABLE snapshots
      ALTER COLUMN risk_index TYPE NUMERIC(5,2) USING risk_index::numeric;
  END IF;

  IF EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_name = 'drift_snapshots' AND column_name = 'risk_index'
      AND data_type <> 'numeric'
  ) THEN
    ALTER TABLE drift_snapshots
      ALTER COLUMN risk_index TYPE NUMERIC(5,2) USING risk_index::numeric;
  END IF;
END $$;
