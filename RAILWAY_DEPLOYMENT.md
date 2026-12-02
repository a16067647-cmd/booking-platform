# Railway deployment notes

The app needs a PostgreSQL database. Without `DATABASE_URL`, `core/config.py` falls back to
`postgresql+asyncpg://localhost/booking`, nothing listens on localhost:5432 in the container,
and the `/health` healthcheck never passes.

On Railway, add a Postgres service to the project and set this variable on the app service:

    DATABASE_URL=${{Postgres.DATABASE_URL}}

`postgresql://` URLs are converted to `postgresql+asyncpg://` automatically.
