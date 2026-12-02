# Feature Additions (Waitlist, Favorites, Referrals, Availability Templates)

## New Models (db/models.py)
- WaitlistEntry
- FavoriteSpecialist
- Referral
- AvailabilityTemplate

## New API Endpoints (api/routers/booking.py)
- POST /api/waitlist — join waitlist for a specialist/date
- GET /api/my-waitlists
- DELETE /api/waitlist/{entry_id}
- POST /api/favorites/{specialist_id}
- GET /api/favorites
- DELETE /api/favorites/{specialist_id}
- GET /api/referral/code

## Next steps required before use
1. Create Alembic migration for the new tables.
2. Update Mini App (webapp/app.js) to call these endpoints.
3. Add Telegram bot handlers for waitlist notifications when slots free up.
4. Implement cancellation priority loss logic in cancel_my_booking.
5. Wire AvailabilityTemplate into specialist schedule update.

Run: alembic revision --autogenerate -m "add waitlist favorites referrals templates"
Then: alembic upgrade head
