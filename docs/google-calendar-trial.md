# Visitor-owned Google Calendar demo

December 4, 2026. Source implementation is **UNVERIFIED**. No tests, builds,
linters, type checks, migrations, services, live provider operations or deployments
have run for this feature. Migration `20261204_0034` is **UNAPPLIED**.

## Visitor flow

The homepage offers **Connect your Google Calendar** beside the existing GHL
demo. Visitors approve Google access without an HVACline account, choose a
calendar they own and a date within 60 days, then select a free 30-minute time.
The review shows calendar, start/end, timezone/UTC offset and duration. A separate
checkbox and **Confirm test appointment** authorize one real event.

Free times cover the entire calendar-local day, excluding that calendar's busy
periods and starts within five minutes. They are demo suggestions, not business
opening hours or availability across other calendars. The backend rechecks busy
periods and ownership before writing. Google Calendar permits overlapping events;
the availability check cannot reserve the slot against simultaneous external edits.

The event has a unique HVACline test title, a private reference, no invited guests
and no event reminders. The request sets `sendUpdates=none`; account-level Google
settings or external automations are outside the demo's control. Use a dedicated
test calendar. No contact record, HVAC appointment or Google Meet is created.

Success appears only after Google returns the event through a separate read and
its reference, title, times, status and lack of guests/recurrence match. The receipt
includes the same Upwork invitation as GHL. Temporary credentials are removed on
success. The event remains in Google Calendar for the visitor to manage/delete.

## Architecture and limits

- Independent `/api/v1/google-trial` API, dedicated Next.js `/api/google-trial`
  allowlist, separate server key, visitor cookie and three isolated tables. No
  staff/customer/development actor, shared calendar, Google staff connection or
  GHL account/session is used. Existing production identity gates are unchanged.
- The HttpOnly, SameSite=Lax cookie expires after 30 minutes without renewal;
  production adds Secure and the `__Host-` prefix. Website-origin checks protect
  mutations; cross-site API reads are rejected. Browser-supplied access headers
  are never forwarded. Opening the homepage alone performs no Google operation.
- OAuth uses confidential server exchange, S256 PKCE and ten-minute,
  browser-bound, single-use state. State is digested and the verifier encrypted.
  The state/verifier is consumed before code exchange, including denial/failure.
  Authorization requests use online access; no refresh token is retained or used.
- Callback: `/api/integrations/google-calendar/callback`. It exchanges server-side,
  returns no code/token/provider body, and uses nonce-protected same-origin popup
  messaging plus `/try-google-calendar` for blocked popups or missing openers.
  Redact callback query strings, bodies and trial/access headers in hosting,
  reverse-proxy and error-monitoring logs. Do not add callback analytics.
- Access tokens and selections use Fernet encryption bound to session and purpose.
  Selections expire after five minutes. Calendar IDs and timezone come from Google;
  confirmation revalidates ownership and metadata. Only owned calendars are shown.
  Local date boundaries convert to UTC before generating slots, including DST;
  repeated local times display different UTC offsets.
- One durable booking attempt per session records the request UUID, keyed payload
  fingerprint and stable Google-compatible event ID before any provider creation.
  Advisory coordination serializes same-session operations. Identical retries
  return the saved result; changed requests are rejected. No provider creation is
  automatically repeated. This is not a claim of global exactly-once delivery.
- Interrupted creation, process failure or mismatched readback never shows success.
  **Check booking status** only reads the saved event ID in its original calendar.
  A missing event remains uncertain and never permits a second write. After access
  expiry/disconnect the visitor must inspect Google Calendar directly.
- Disconnect removes local access without deleting the event or revoking the
  Google app grant. Revocation is managed in the visitor's Google Account. Closing
  the dialog does not cancel an in-flight request. One session cannot reconnect
  after disconnect or book a second event; cookies expire naturally after 30 minutes.
- Default bounds: 100 new sessions per UTC day, 60 requests/session/minute, 25-second
  operation budget, bounded responses and at most 1,000 listed calendars. Aggregate
  daily started/connected/booked/completed counts contain no contact identities;
  completion is recorded at most once. They do not measure Upwork attribution.
- The existing job runner clears expired credentials/verifiers in bounded batches,
  deletes session/booking records seven days after expiry and aggregate counts
  after 90 days. Expired access is rejected even if cleanup is late. Keep worker
  cleanup configured until sessions drain when disabling new API demos.

## Owner setup — not performed

1. Review forward migration `20261204_0034` after `20261203_0033`. It adds
   `google_trial_sessions`, `google_trial_bookings` and `google_trial_daily`.
   Bookings have a restrictive unique session foreign key. Downgrade refuses while
   sessions exist. Apply it to the deliberately selected application database before
   enabling the API/worker flag; this task has applied no migration to any target.
2. Enable Google Calendar API in the intended Google Cloud project. Create a
   **Web application** OAuth client dedicated to this visitor demo. Configure Google
   Auth Platform Branding/Audience/Data Access with accurate application details
   and policy links. External testing requires adding approved test users. Review
   Google's sensitive-scope verification requirements before wider public use;
   a homepage entry does not grant all visitors access to a testing-mode app.
3. Register the exact HTTPS callback, for example:
   `https://www.hvacline.online/api/integrations/google-calendar/callback`.
   Its origin must match backend `WEB_ORIGIN`. Set the same callback on API and web.
   Local HTTP is accepted only for localhost development. Keep the GHL callback
   and existing staff Google callback separate.
4. Declare the three requested scopes:

   ```text
   https://www.googleapis.com/auth/calendar.calendarlist.readonly
   https://www.googleapis.com/auth/calendar.events.owned
   https://www.googleapis.com/auth/calendar.events.freebusy
   ```

   These support calendar selection, creating/reading the test event on an owned
   calendar, and reading busy times. No Gmail, Contacts, profile or offline scope
   is requested. The event permission also allows changes/deletion on owned calendars;
   the demo's own API exposes only one creation and reads of its saved event.
5. Configure the backend in its secret manager, initially disabled:

   ```dotenv
   GOOGLE_TRIAL_ENABLED=false
   GOOGLE_TRIAL_TOKEN_ENCRYPTION_KEY=
   GOOGLE_TRIAL_CLIENT_ID=
   GOOGLE_TRIAL_CLIENT_SECRET=
   GOOGLE_TRIAL_REDIRECT_URI=https://www.hvacline.online/api/integrations/google-calendar/callback
   GOOGLE_TRIAL_PORTAL_SECRET=
   GOOGLE_TRIAL_DAILY_LIMIT=100
   ```

   Use a dedicated Fernet encryption key and separate random portal key of at least
   32 characters, distinct from other access keys and secrets. Never put values in
   source, chat, notes or `NEXT_PUBLIC_` variables. Existing `GOOGLE_CALENDAR_ENABLED`
   and staff `GOOGLE_CLIENT_*` settings are not required by this independent demo.
6. Configure the Next.js server with matching `GOOGLE_TRIAL_PORTAL_SECRET` and
   `GOOGLE_TRIAL_REDIRECT_URI`, plus the existing HTTPS `NEXT_PUBLIC_API_BASE_URL`.
   OAuth client secret and encryption key belong only on the API.
7. Configure the existing worker with `GOOGLE_TRIAL_ENABLED=true` and the matching
   encryption key after migration. It needs no visitor OAuth client secret to purge
   expired records. Confirm worker cadence/backlog through the owner's process.
8. Deploy compatible API/frontend deliberately; enable the API flag for a supervised
   pilot after setup/migration. Provider consent, hosting settings, migration execution,
   publication and runtime acceptance are separate operations, unperformed here.

For a separately reviewed development application database, the migration command
is `APP_ENVIRONMENT=development .venv/bin/alembic upgrade 20261204_0034`.
Confirm the exact database first; adapt the environment deliberately for another
target. This command was not executed.

## Deferred owner commands

From the repository root, with existing dependencies installed:

```sh
PYTHONPATH=apps/backend/src APP_ENVIRONMENT=test .venv/bin/python -m pytest tests/test_google_trial.py tests/test_google_trial_routes.py
npm run test:web -- src/features/google-trial src/features/ghl-trial src/app/page.test.ts
npm run verify:web
.venv/bin/ruff check apps/backend/src/insurance_operations/google_trial apps/backend/src/insurance_operations/database/models/google_trial.py migrations/versions/20261204_0034_google_trial.py tests/google_trial_helpers.py tests/test_google_trial.py tests/test_google_trial_routes.py tests/database/test_google_trial.py
.venv/bin/mypy apps/backend/src
```

Only with an **isolated disposable** `TEST_DATABASE_URL`; fixtures downgrade,
rebuild and remove database contents, so never target the application database:

```sh
PYTHONPATH=apps/backend/src APP_ENVIRONMENT=test .venv/bin/python -m pytest tests/database/test_google_trial.py tests/database/test_ghl_trial.py tests/database/test_migrations.py tests/database/test_table_ownership.py tests/database/test_booking_jobs.py
```

## Manual acceptance — pending

1. On `/` and `/try-google-calendar`, check mobile/desktop, both themes, keyboard
   focus/trapping/restoration and screen-reader labels. Verify both homepage demos
   wrap cleanly and GHL, chat and call controls remain usable. Check the unavailable
   message with the Google flag off or frontend settings absent.
2. Using a permitted test Google account, exercise approval, denial, partial scopes,
   cancelled/blocked popup and same-tab continuation. Inspect missing/wrong/replayed/
   expired state and mismatched visitor cookies with synthetic inputs. No approval
   may transfer between browsers or between GHL and Google trials.
3. Inspect browser network/HTML/storage for accidental code/token/secret exposure.
   Test revoked/expired access, Workspace restrictions, no owned calendars, malformed
   timezone and failed/rate-limited Google responses. None may fabricate a calendar
   or free time. Check calendar-local midnight and both DST transitions.
4. In a dedicated owned test calendar, choose a date/time and confirm the separate
   checkbox. Verify one 30-minute event with matching title, calendar and start/end;
   no guests, reminders, contact or HVAC record. Confirm the verified success receipt
   and Upwork invitation, credential removal, and manual event deletion in Google.
5. With mocks/supervised acceptance, exercise double clicks, concurrent tabs, slot
   becoming busy, metadata/ownership changes, request timeout, process interruption,
   bad readback and missing event. Check status must only read and never create a
   replacement. Check disconnect/expiry and local credential cleanup separately
   from Google grant revocation. No local deletion should delete Google events.
6. Confirm persistent daily/session limits, once-only completion count and cleanup
   retention on disposable data. Assess actual enquiries separately from demo counts.

Official references: [OAuth web-server flow](https://developers.google.com/identity/protocols/oauth2/web-server),
[Google Auth Platform setup](https://developers.google.com/workspace/guides/configure-oauth-consent),
[scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification),
[Calendar scopes](https://developers.google.com/workspace/calendar/api/auth),
[Calendar list](https://developers.google.com/workspace/calendar/api/v3/reference/calendarList/list),
[busy times](https://developers.google.com/workspace/calendar/api/v3/reference/freebusy/query),
[event creation](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert),
[event readback](https://developers.google.com/workspace/calendar/api/v3/reference/events/get).
