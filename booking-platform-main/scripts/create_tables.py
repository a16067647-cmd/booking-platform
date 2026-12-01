"""Initialize a new PostgreSQL database and enforce booking overlap integrity."""
import asyncio
from sqlalchemy import text
from db.session import engine
from db.models import Base

EXCLUSION_CONSTRAINT = """
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'ex_bookings_no_overlap') THEN
    ALTER TABLE bookings
      ADD CONSTRAINT ex_bookings_no_overlap
      EXCLUDE USING gist (
        specialist_id WITH =,
        tsrange(start_time, end_time, '[)') WITH &&
      ) WHERE (status IN ('pending', 'accepted'));
  END IF;
END $$;
"""

async def main():
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text(EXCLUSION_CONSTRAINT))
    print("Tables and booking integrity constraint initialized.")

if __name__ == "__main__":
    asyncio.run(main())
