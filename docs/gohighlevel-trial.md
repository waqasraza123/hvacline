# Visitor-owned GoHighLevel booking demo

Implemented in source on December 1, 2026. **UNVERIFIED**. No tests, builds,
linters, type checks, migrations, services, live GHL operations or deployments
were run during implementation. Formatters were used only to edit the new source
files. On December1 the owner authorized the migration: the configured Neon
**development** database was already at the sole revision `20261201_0032`.
A pinned Alembic upgrade completed with no pending DDL; readback confirmed all
three trial tables and booking/session ownership. Do not reapply this completed
revision on that target. Other targets, provider setup and runtime acceptance
remain separate; no feature flags or secrets were changed.

## Visitor flow

The homepage and public dashboard GoHighLevel section offer **Connect your own
GHL account**. A dialog starts a private 30-minute session without HVACline
signup. GHL handles OAuth login and approval in a popup; a same-tab link and
`/try-ghl` resume the flow when popups or opener messaging are unavailable.

The visitor selects an account if necessary, chooses a supported calendar and
date, selects an available time, and enters their own name and email. A separate
checkbox confirms the displayed calendar/date/time/timezone/duration and the
creation of a real appointment and, when necessary, a GHL contact. Existing
contacts matched unambiguously by email are reused without updates.

The backend creates the appointment with GHL free-slot/date validation enabled
and `toNotify=false`, then reads it back and verifies its identity, destination,
contact, times and confirmed status. This does not prevent existing workflows
from reacting to a newly created contact. Use a dedicated test calendar and the
visitor's own contact details. No opportunities, notes or campaigns are created.

Only a verified appointment shows the completion popup:

> **Your test appointment is booked!**
>
> Check your selected GoHighLevel calendar to see it.
>
> Want this connected to your business? Reach out to the developer on Upwork.

The popup includes the appointment details and Done. There is no signup or
pricing redirect, contact form or invented Upwork profile URL.

## Architecture and boundaries

- The independent `/api/v1/ghl-trial` module does not use development actors,
  customer/staff sessions, administrator keys, shared demo credentials, local
  service areas, workspaces, HVAC appointments or the CRM export outbox.
- Next.js exposes an explicit `/api/ghl-trial` allowlist and sends only its
  dedicated server key and opaque visitor cookie to the backend. The cookie is
  HttpOnly, SameSite=Lax, lasts at most 30 minutes without renewal, and is Secure
  with the `__Host-` prefix in production. Mutations require the website origin.
- OAuth state is random, browser-bound, stored only as a digest, expires after
  10 minutes and is consumed before code exchange. Marketplace installation
  currently does not support PKCE; use the confidential server exchange and
  state validation described in the official OAuth guide below.
- The callback exchanges codes server-side and returns a page containing no
  code, token or provider body. It uses nonce-protected same-origin messaging,
  no-referrer/no-store headers, and a `/try-ghl` fallback. Configure hosting,
  proxies and error monitoring to redact callback query strings, request bodies
  and authorization/trial headers. OAuth necessarily delivers its initial code
  in the callback URL; never capture that URL in browser analytics or notes.
- Credentials are Fernet encrypted and bound to the session and selected
  location/company. Refresh tokens are discarded. Access is rejected after the
  session or provider token expires. Credentials are removed on verified success,
  disconnect, an observed expired-session request, or expired-session cleanup.
- Supported calendars are active personal, round-robin and event calendars
  with one fixed duration of at most 480 minutes. The location timezone is used
  for display and availability; GHL enforces calendar rules. Visitors can browse
  the next 60 days. Issued selections are bound to the session/location/calendar
  and expire after five minutes. Confirmation rechecks availability.
- One durable attempt per session binds a request UUID and keyed payload
  fingerprint. A separate advisory coordinator serializes each session while
  provider intent/checkpoints commit in independent transactions. Concurrent
  requests fail busy; identical retries return the saved result. There is no
  automatic provider POST retry or claim of globally exactly-once writes.
- A lost appointment response can be reconciled through Check booking status:
  search for the exact stable test title in the original calendar/time range,
  then verify the full appointment by ID. Zero/ambiguous/mismatched results
  never authorize another creation. A contact creation with an unknown outcome
  remains unresolved for manual GHL review and Upwork assistance. Process crashes
  preserve creation intent and cannot reset the demo to permit another write.
- Disconnecting or closing the dialog does not undo an in-flight operation.
  Disconnect does not delete appointments/contacts or uninstall the Marketplace
  app. The visitor manages those in GHL, including Connected Apps permissions.
- Default bounds: 100 new sessions per UTC day, 60 requests per session/minute,
  one selected account, bounded provider responses and a 25-second operation
  budget. Agency location discovery uses installed-only and installer-access
  filters; selection revalidates access and scans at most 1,000 locations.

## Reported “The GHL demo is not available yet” message

The exact message in the reported screenshot is generated by the Next.js trial
proxy before it contacts the API. Its configuration guard rejects a missing or
malformed `GHL_TRIAL_PORTAL_SECRET` or `NEXT_PUBLIC_API_BASE_URL`. It is separate
from the backend's disabled-feature message and is not evidence of migration
failure. The configured development database is already at0032.

On December1, inspection of local `.env` and `apps/web/.env` found no trial
portal key or OAuth app settings; the trial flag is absent/default off. Those
local files do not establish what is configured in hosted Vercel or Render.

For the public website, configure the matching server-only trial portal secret
on the Vercel frontend and Render API, and retain the frontend's correct API URL.
The frontend also needs the registered callback URL. The API needs the OAuth
client ID/secret, app ID, encryption key and matching callback described below;
enable its trial flag only after those values are configured. Apply hosted
settings through the owner's deployment process. Never put trial secrets in
`NEXT_PUBLIC_` variables, screenshots, documentation or chat messages. Completing
the database migration alone does not provision this OAuth app or its secrets.

## White-label redirect URL restriction — December2

The owner reported GHL rejecting the former callback with “The redirect uri
contains a Highlevel reference.” The canonical public callback is now
`https://www.hvacline.online/api/integrations/calendar/callback`. Register it in
Marketplace Auth and set the identical `GHL_TRIAL_REDIRECT_URI` on the API and
Next.js servers; retain the existing exact website origin. Local development
uses the same neutral path on its localhost origin.

The frontend callback route and backend path validation are updated together.
Deploy both compatible sources before testing the new callback. The former
public `/api/ghl-trial/callback` route is removed. Server-only integration endpoint
names and secret variable names are unchanged; they are not registered redirect
URLs. No new key, schema, scope, provider operation or flag change is needed for
this path correction. Source and provider acceptance remain UNVERIFIED.

## Owner setup — not performed

1. Review forward migration `20261201_0032` after `20261126_0031` and its pending
   prerequisites. It adds `ghl_trial_sessions`, `ghl_trial_bookings` and
   `ghl_trial_daily`, independent of agencies. The configured development target already has it; other targets require
   applying it before enabling the API or worker trial flag. There are no live provider operations in the migration.
   Downgrade refuses while trial sessions exist; disable and drain trials first.
2. Create/configure a GHL Marketplace OAuth app targeted to **Sub-account**,
   installable by agency and sub-account administrators. Use a private app for
   the pilot. The current private-app policy limits installation to five agencies;
   broader use needs public distribution or an approved security review.
3. Register exactly the website callback, for example
   `https://www.hvacline.online/api/integrations/calendar/callback`. Its origin must equal
   the API's `WEB_ORIGIN`; local HTTP is accepted only for localhost development.
   Choose one canonical host and use it consistently.
4. Generate OAuth client credentials in the app sidebar under **Manage →
   Secrets → Client Keys → Add**. Name the pair and save; copy the client secret
   immediately because it is shown only once. Current Marketplace creation docs
   place keys under Manage/Secrets; the older OAuth guide's Auth-page navigation
   does not match the owner's current UI. The52 Auth titles are scope categories,
   not client credentials. Configure the API server without putting secret values
   in code or notes:

   ```dotenv
   GHL_TRIAL_ENABLED=false
   GHL_TRIAL_TOKEN_ENCRYPTION_KEY=
   GHL_TRIAL_CLIENT_ID=
   GHL_TRIAL_CLIENT_SECRET=
   GHL_TRIAL_APP_ID=
   GHL_TRIAL_REDIRECT_URI=https://www.hvacline.online/api/integrations/calendar/callback
   GHL_TRIAL_PORTAL_SECRET=
   GHL_TRIAL_DAILY_LIMIT=100
   ```

   Generate a dedicated Fernet encryption key and a separate random portal key
   of at least 32 characters in the secret manager. The portal key must differ
   from existing customer/staff/development access keys and trial encryption and
   client secrets. Enabled settings fail startup when required configuration is
   absent or the callback is invalid. No `GHL_ENABLED`, customer identity or
   shared public demo activation is needed.
5. Request these app scopes: `contacts.readonly`, `contacts.write`,
   `calendars.readonly`, `calendars/events.readonly`, `calendars/events.write`,
   `locations.readonly`, `oauth.readonly`, `oauth.write`. The last two support
   agency installation: list accessible installed locations and exchange the
   company token for the selected location's token. Location API calls require
   only the first six scopes. No agency-wide record writes are performed.
6. On the Next.js server set the matching `GHL_TRIAL_PORTAL_SECRET` and
   `GHL_TRIAL_REDIRECT_URI`, plus the existing HTTPS `NEXT_PUBLIC_API_BASE_URL`.
   GHL app credentials and encryption keys belong only on the backend.
7. Configure the existing job runner with `GHL_TRIAL_ENABLED=true` and the same
   trial encryption key after migration. It purges expired credentials in bounded
   batches, deletes trial records seven days after expiry, and retains aggregate
   counters for 90 days. API checks reject expired access even if cleanup is late.
   Review scheduler cadence/backlog so physical cleanup runs regularly; no new
   background service is introduced. To stop new demos, disable the API flag
   while retaining worker cleanup until existing sessions and retention drain.
8. Deploy compatible API/web source deliberately, then enable the API trial flag
   for an owner-supervised pilot. Deployment, app setup, secret provisioning,
   migrations and live booking acceptance remain separate owner operations.

## Deferred owner commands

### Account selection is already complete — December 3

`GHL_TRIAL_LOCATION_NOT_REQUIRED` is an application state guard, returned by
account-list/selection requests when the session no longer needs that step.
It does not alone prove the session is connected: use **Refresh session status**
to read the current step. The source did not recover this state disagreement.
The web client now retains structured API error codes and performs one status
refresh for this specific error, rendering calendars if connected or the actual
current session state otherwise. It clears obsolete account choices/pagination
and approval continuation when leaving their respective steps. It never repeats
the selection request; all other failures remain visible. Backend ownership,
accessible-location validation and booking confirmation rules are unchanged.

Source and regression inputs are local and UNVERIFIED; no checks were executed.
This slice requires only frontend deployment, with no new settings or migration.
Owner commands:

```sh
npm run test:web -- src/features/ghl-trial
npm run verify:web
```

Manual checks: direct sub-account approval should open calendars; agency approval
should list accounts and proceed after selection. With two tabs sharing one demo
session, select an account in one and use the stale account list, More accounts
or selection in the other. Confirm it loads current status and calendars without
repeating selection. Confirm disconnected/expired/denied sessions and permission
or provider failures remain accurate and actionable; check no booking is submitted
or retried during recovery. The exact trigger for the owner's report remains
unreproduced; this addresses the verified missing state-recovery handling.

### Login opens Marketplace without completing approval — December 3

The trial now generates the documented `/v2/oauth/chooselocation` installation
URL with `loginWindowOpenMode=self`. HighLevel's
[official authorization source](https://github.com/GoHighLevel/highlevel-api-docs/blob/main/docs/oauth/Authorization.md)
documents a separate login tab as the default when that parameter is absent.
This matches the reported symptom, but the live cause and repair remain
UNVERIFIED. Marketplace login alone is not installation approval: the user must
select an accessible GHL agency/sub-account and grant access before the callback.

Deploy the compatible frontend first (it accepts both installation paths), then
the backend that emits v2 URLs. No environment or migration change is required.
Start a fresh approval from the demo after deployment. Login should remain in
that approval window, proceed to account selection and return to the existing
callback after consent. If GHL leaves the user at Marketplace, return to the demo
and choose **Resume approval in this tab**; this reuses the pending approval
instead of issuing a new state. After ten minutes, start a new approval because
the pending state expires. Also check decline, blocked popups, the existing
same-tab fallback and callback rejection for missing/mismatched/replayed state.

Focused owner commands (not executed):

```sh
PYTHONPATH=apps/backend/src APP_ENVIRONMENT=test .venv/bin/python -m pytest tests/test_ghl_trial.py tests/test_ghl_trial_routes.py
npm run test:web -- src/features/ghl-trial
npm run verify:web
```

These commands were **not executed**. From the repository root, with the existing
development dependencies installed:

```sh
PYTHONPATH=apps/backend/src APP_ENVIRONMENT=test .venv/bin/python -m pytest tests/test_ghl_trial.py tests/test_ghl_trial_routes.py
npm run test:web -- src/features/ghl-trial src/app/page.test.ts
npm run verify:web
.venv/bin/ruff check apps/backend/src/insurance_operations/ghl_trial apps/backend/src/insurance_operations/database/models/ghl_trial.py migrations/versions/20261201_0032_ghl_trial.py tests/ghl_trial_helpers.py tests/test_ghl_trial.py tests/test_ghl_trial_routes.py tests/database/test_ghl_trial.py
.venv/bin/mypy apps/backend/src
```

The following requires an explicitly isolated disposable `TEST_DATABASE_URL`.
Database fixtures downgrade/rebuild and tear down the target; never select a
shared development or production database:

```sh
PYTHONPATH=apps/backend/src APP_ENVIRONMENT=test .venv/bin/python -m pytest tests/database/test_ghl_trial.py tests/database/test_migrations.py tests/database/test_table_ownership.py tests/database/test_booking_jobs.py
APP_ENVIRONMENT=test .venv/bin/alembic check
```

For a separately reviewed deployment database, the migration command is
`APP_ENVIRONMENT=development .venv/bin/alembic upgrade head` (use production only
when deliberately targeting that environment). Confirm the selected database
and prerequisites before running it. The configured development target is already at0032; this
command is for another deliberately selected target, not a reason to rerun it.

## Manual acceptance and conversion measurement

1. Open the homepage and public GoHighLevel dashboard section anonymously on
   desktop/mobile, in both themes, and with keyboard/screen reader navigation.
   Confirm focus trapping/restoration, useful errors when disabled and no signup.
2. Test approval, decline, closing the popup, blocked popups and same-tab
   continuation. Confirm only the originating browser can resume. Inspect
   network/HTML/storage for credentials, codes, contact data in errors, and
   accidental forwarding of customer/staff/browser-provided authorization.
3. Exercise both direct sub-account and agency installations; verify only
   installed accounts accessible to the installer can be selected. Test missing
   scopes, a revoked token, invalid timezone, empty calendars and unsupported
   calendar types. No substitute calendar or fabricated slots may appear.
4. Select a test calendar/time and explicitly approve your own details. Confirm
   one correctly titled GHL appointment with matching contact/time/status and a
   verified receipt. Existing matching contacts must remain unchanged. Check
   disabled appointment notifications and any contact workflows in the test account.
5. With mocks/supervised tests, exercise stale slots, timezone/DST boundaries,
   double clicks, concurrent tabs, lost contact/appointment responses, a process
   interruption, bad readback, rate limiting and expiry. No uncertain result may
   claim success or cause another provider creation. Check status must perform
   only reads; compare the durable reference with the GHL record.
6. Confirm the final popup contains the exact Upwork invitation, appointment
   details and Done. No contact form, profile link, signup or pricing redirect
   appears. Credentials must already be removed. Manage test records and uninstall
   the demo app in GHL; verify disconnect makes no provider deletion call.
7. Inspect aggregate `ghl_trial_daily` counts: `started` is a private session
   opened, `connected` is successful location validation, `booked` is verified
   appointment completion, and `completed` is receipt-popup display reported by
   the browser. Reopening the popup must not count again. Counters contain only
   UTC dates and totals, with no visitor/contact identifiers. There is no browser
   tracking provider, public analytics endpoint, impression tracking or Upwork
   attribution. Compare demo completion rates and assess actual Upwork enquiries
   separately; these counts alone do not establish causal conversion uplift.

Official references: [Marketplace app setup and Secrets](https://marketplace.gohighlevel.com/docs/oauth/CreateMarketplaceApp/),
[OAuth installation](https://marketplace.gohighlevel.com/docs/Authorization/OAuth2.0/),
[distribution policy](https://help.gohighlevel.com/support/solutions/articles/155000002141-marketplace-app-distribution-type),
[appointment creation](https://marketplace.gohighlevel.com/docs/ghl/calendars/create-appointment/index.html),
[installed locations](https://marketplace.gohighlevel.com/docs/ghl/oauth/get-installed-location/index.html).
