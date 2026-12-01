-- Apply during a maintenance window after reviewing existing duplicate rows.
-- Run with a PostgreSQL owner role. Back up the database first.
ALTER TABLE users ALTER COLUMN telegram_id TYPE BIGINT;
ALTER TABLE invite_keys ALTER COLUMN created_by TYPE BIGINT;
ALTER TABLE payments ALTER COLUMN marked_by TYPE BIGINT;
ALTER TABLE audit_log ALTER COLUMN actor_telegram_id TYPE BIGINT;

-- Remove duplicate customer records before adding this constraint.
-- Keep the oldest record per (user_id, specialist_id), and repoint booking
-- customer_id references before deleting duplicates if duplicates exist.
CREATE UNIQUE INDEX IF NOT EXISTS uq_customer_user_specialist
  ON customers (user_id, specialist_id);

CREATE INDEX IF NOT EXISTS ix_bookings_specialist_time_status
  ON bookings (specialist_id, start_time, status);

ALTER TABLE services
  ADD CONSTRAINT ck_service_price_nonnegative CHECK (price >= 0);
ALTER TABLE services
  ADD CONSTRAINT ck_service_duration_range CHECK (duration_minutes BETWEEN 5 AND 720);
ALTER TABLE bookings
  ADD CONSTRAINT ck_booking_start_before_end CHECK (start_time < end_time);

-- Strong database-level overlap protection for concurrent booking writes.
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE bookings
  ADD CONSTRAINT ex_bookings_no_overlap
  EXCLUDE USING gist (
    specialist_id WITH =,
    tsrange(start_time, end_time, '[)') WITH &&
  ) WHERE (status IN ('pending', 'accepted'));

CREATE TABLE IF NOT EXISTS reminder_logs (
  id UUID PRIMARY KEY,
  booking_id UUID NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
  reminder_type VARCHAR(32) NOT NULL,
  sent_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  CONSTRAINT uq_reminder_booking_type UNIQUE (booking_id, reminder_type)
);
CREATE INDEX IF NOT EXISTS ix_reminder_logs_booking_id ON reminder_logs (booking_id);
