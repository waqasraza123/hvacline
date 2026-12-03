# Customer website passkeys

Implementation and runtime acceptance are **UNVERIFIED**. On December 3, the
owner-authorized migration upgraded the configured Neon application database from
`20261201_0032` to `20261203_0033`. Narrow readback confirmed both new tables
(8 and 6 columns) and their restrictive foreign keys. Other targets require their
own migration. No tests, type checks, linters, builds, services, provider operations
or deployment commands ran. Backend dependencies were not installed locally.

Customer website login now supports passkeys. On a secure, supported browser,
`/login` offers passkey autofill where conditional mediation is available and an
explicit **Sign in with a passkey** button. The browser/device may use fingerprint,
face recognition or its unlock method; a website cannot require a fingerprint
specifically or inspect biometric enrollment. This follows the
[WebAuthn standard](https://www.w3.org/TR/webauthn-3/). Password login remains
available. Native mobile, staff workspace and third-party GHL login are unchanged.

A verified passkey replaces the password step. Existing mandatory authenticator
MFA still runs before a full customer session is issued. Signup/recovery still
require authenticator enrollment and recovery-code acknowledgement. After MFA,
customers without an active passkey are offered optional enrollment when a
verifying platform authenticator is available. **Skip for now** continues the
original booking, billing, callback, website or telephone-access intent.

`/account/security`, linked from the booking header, lists and removes the signed-in
customer's passkeys. Adding one requires a current full session verified by MFA
within the last ten minutes. Enrollment requires a discoverable platform passkey
and device verification. Cancellation keeps password sign-in available; uncertain
registration results can be reviewed in Sign-in security before another attempt.
Removing an entry stops future website assertions with it; the device/password
manager may retain its own entry. Authenticator recovery increments the existing
factor version, so previous passkeys cannot authenticate and must be replaced.

## Setup and release order

1. Install the updated backend package, which pins `webauthn==2.7.0` for the
   existing Cryptography 46 range. No frontend dependency was added. Verification
   uses [Duo's WebAuthn library](https://duo-labs.github.io/py_webauthn/).
2. Apply migration `20261203_0033` after `20261201_0032` to the intended application
   database before enabling passkeys. The configured Neon application target is **APPLIED**, with revision readback; other targets remain uninspected. It adds
   `customer_passkeys` and `customer_passkey_challenges`; no existing login/session
   schema changes. Downgrade refuses while saved passkeys exist.
3. Deploy the compatible API and frontend. Keep `CUSTOMER_PASSKEYS_ENABLED=false`
   until dependencies, migration and sources are ready. Then set it to `true` on
   the API. No public frontend secret or native setting is required. Existing
   customer portal, MFA configuration and development gates remain required.
4. `WEB_ORIGIN` must be the exact HTTPS website origin serving the login page.
   HTTP localhost is allowed for local development. The relying-party ID is that
   origin's hostname, not an arbitrary parent domain. Register on the canonical
   hostname: switching between bare and `www` hosts, preview domains or local and
   hosted origins does not reuse that site's enrollment. Browser API support and
   device/password-manager policy determine which unlock methods are offered.

The API stores public credential material, signature counters and the existing MFA
factor version, never biometric templates or private passkey keys. Five-minute
ceremonies use separate random browser tokens in strict HttpOnly cookies; only
their hashes persist. Tokens are deleted atomically before processing a response,
including failed attempts. Exact origin/RP/challenge, presence, user verification,
signature, account handle and counter checks are required. Registration additionally
binds to the initiating full session. Embedded/cross-origin ceremonies are rejected.
Existing authentication throttles apply; a customer can hold ten active passkeys.
Expired challenges are cleared during later options requests. Signing in from
multiple tabs can replace the browser's pending login cookie: start a fresh prompt
in the tab being used. There is no automatic retry of failed ceremonies.

## Owner setup and verification commands

From the repository root, install the updated backend dependencies:

```sh
.venv/bin/python -m pip install -e '.[dev]'
```

The configured Neon target is already at `0033`; do not repeat migration solely
because older notes say unapplied. For another application target, load its
configuration privately and apply the forward migration before enabling the flag:

```sh
APP_ENVIRONMENT=development .venv/bin/python -m alembic upgrade head
```

Focused unit/browser checks and the existing full web verification:

```sh
PYTHONPATH=apps/backend/src APP_ENVIRONMENT=test .venv/bin/python -m pytest tests/test_customer_passkeys.py tests/test_customer_mfa.py tests/test_customer_mfa_settings.py
npm run test:web -- src/features/customer/passkeys.test.ts 'src/app/api/account/[action]/route.test.ts'
npm run verify:web
.venv/bin/ruff check apps/backend/src/insurance_operations/customer_access/passkeys.py apps/backend/src/insurance_operations/customer_access/passkey_routes.py apps/backend/src/insurance_operations/database/models/customer_passkey.py migrations/versions/20261203_0033_customer_passkeys.py tests/test_customer_passkeys.py tests/database/test_customer_passkeys.py
.venv/bin/mypy
```

Load a separate **disposable** `TEST_DATABASE_URL` privately before database checks.
The database fixture downgrades and rebuilds its target. Never use the application
or shared database for these commands:

```sh
PYTHONPATH=apps/backend/src APP_ENVIRONMENT=test .venv/bin/python -m pytest tests/database/test_customer_passkeys.py tests/database/test_customer_mfa.py tests/database/test_table_ownership.py tests/database/test_migrations.py
```

## Owner manual checks — not executed

- On fingerprint-capable Chrome/Edge and Safari, sign in with password and MFA,
  save recovery codes if applicable, accept the optional enrollment and confirm
  the native prompt. Repeat on a face-only device and a device without configured
  biometrics; labels must not promise a specific unlock method. Skip enrollment
  and confirm the original destination in every supported auth intent.
- Sign out, return to `/login`, focus the email field and select the saved passkey
  if autofill is supported. Also exercise the explicit button. Verify that device
  success leads to authenticator verification and grants no customer access until
  that succeeds. Password, cancellation, denial, unsupported browser, disabled
  flag, offline API, expired challenge and lost response must remain recoverable.
- Check duplicate enrollment, adding after ten minutes, expiry/logout during
  enrollment, altered signature/handle/origin/RP, replay, parallel tabs and recovery.
  Old passkeys must fail after authenticator replacement. Remove a passkey and
  confirm its next assertion fails. A different account must never see, remove or
  attach a credential using another account's enrollment ceremony.
- Inspect desktop/mobile layout, keyboard focus, loading/error announcements,
  both themes and existing booking/billing/callback/telephone/website redirects.
  An active booking conversation must still prevent security-page navigation.
