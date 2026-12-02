-- Run after taking a verified PostgreSQL backup.
-- Existing specialists are grandfathered as approved; new registrations default to pending.
DO $$ BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = current_schema()
      AND table_name = 'specialists'
      AND column_name = 'approval_status'
  ) THEN
    ALTER TABLE specialists
      ADD COLUMN approval_status VARCHAR(20) NOT NULL DEFAULT 'approved';
  END IF;
END $$;
ALTER TABLE specialists ALTER COLUMN approval_status SET DEFAULT 'pending';
-- Payments are deferred for this launch: remove legacy trial expiry for trial-only accounts.
UPDATE specialists SET subscription_status = 'active', due_date = NULL
WHERE subscription_status = 'trial';
CREATE INDEX IF NOT EXISTS ix_specialists_approval_status
  ON specialists (approval_status);

DO $$ BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'ck_specialist_approval_status'
  ) THEN
    ALTER TABLE specialists
      ADD CONSTRAINT ck_specialist_approval_status
      CHECK (approval_status IN ('pending', 'approved', 'rejected'));
  END IF;
END $$;
