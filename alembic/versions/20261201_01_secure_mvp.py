"""Initialize/update booking schema and enforce booking integrity."""
from alembic import op
from sqlalchemy import text
from db.models import Base

revision = "20261201_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    # Creates missing tables for a fresh database. Existing tables are not dropped.
    Base.metadata.create_all(bind=bind)
    op.execute("ALTER TABLE users ALTER COLUMN telegram_id TYPE BIGINT")
    op.execute("ALTER TABLE invite_keys ALTER COLUMN created_by TYPE BIGINT")
    op.execute("ALTER TABLE payments ALTER COLUMN marked_by TYPE BIGINT")
    op.execute("ALTER TABLE audit_log ALTER COLUMN actor_telegram_id TYPE BIGINT")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_customer_user_specialist ON customers (user_id, specialist_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_bookings_specialist_time_status ON bookings (specialist_id, start_time, status)")
    # Preserve existing businesses as approved; all future ORM registrations default to pending.
    op.execute(text("""
    DO $$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='specialists' AND column_name='approval_status') THEN
        ALTER TABLE specialists ADD COLUMN approval_status VARCHAR(20) NOT NULL DEFAULT 'approved';
      END IF;
    END $$;
    """))
    op.execute("ALTER TABLE specialists ALTER COLUMN approval_status SET DEFAULT 'pending'")
    op.execute("UPDATE specialists SET subscription_status = 'active', due_date = NULL WHERE subscription_status = 'trial'")
    op.execute("CREATE INDEX IF NOT EXISTS ix_specialists_approval_status ON specialists (approval_status)")
    op.execute(text("""
    DO $$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_specialist_approval_status') THEN
        ALTER TABLE specialists ADD CONSTRAINT ck_specialist_approval_status CHECK (approval_status IN ('pending','approved','rejected'));
      END IF;
    END $$;
    """))
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute(text("""
    DO $$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_service_price_nonnegative') THEN
        ALTER TABLE services ADD CONSTRAINT ck_service_price_nonnegative CHECK (price >= 0);
      END IF;
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_service_duration_range') THEN
        ALTER TABLE services ADD CONSTRAINT ck_service_duration_range CHECK (duration_minutes BETWEEN 5 AND 720);
      END IF;
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_booking_start_before_end') THEN
        ALTER TABLE bookings ADD CONSTRAINT ck_booking_start_before_end CHECK (start_time < end_time);
      END IF;
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ex_bookings_no_overlap') THEN
        ALTER TABLE bookings ADD CONSTRAINT ex_bookings_no_overlap
          EXCLUDE USING gist (specialist_id WITH =, tsrange(start_time, end_time, '[)') WITH &&)
          WHERE (status IN ('pending', 'accepted'));
      END IF;
    END $$;
    """))


def downgrade():
    raise RuntimeError("Destructive downgrade is disabled. Restore a verified database backup instead.")
