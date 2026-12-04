# Implementation and production-readiness audit

Current homepage review: **December 4, 2026**. Reviewed source:
`968f77dc4c15a8eb93c4dfc2408083041d8ea79a`.

The requested results are rendered directly on `/`, at
`/#implementation-audit`, between the hero/badges and closing action. The hero
links to the report. Current feature definitions, grades and
immutable GitHub evidence links live in
`apps/web/src/features/implementation-audit/audit.ts`; the server-rendered
component uses native disclosure controls and the existing theme tokens.

## Current top 20 — December 4

The homepage displays exactly twenty selected feature assessments. ElevenLabs
comes first, followed by the other provider integrations. This is presentation
priority rather than a measured security or provider-quality ranking:

1. ElevenLabs voice and text integration.
2. GoHighLevel demo, CRM and voice booking.
3. Google Calendar demo and booking sync.
4. Twilio and Telnyx phone integration.
5. WhatsApp voice integration.
6. Resend emails, reminders and staff alerts.
7. Stripe sandbox checkout and maintenance billing.
8. Outbound demonstration calls and SMS verification.
9. Customer accounts, passkeys and MFA.
10. Multilingual voice.
11. Shared external provider error notifications.
12. HVAC intake and appointment lifecycle.
13. Persistent customer memory.
14. Approved knowledge and receptionist settings.
15. Operations dashboard and staff follow-up.
16. Business onboarding and staff roles.
17. Browser-approved telephone account access.
18. Configurable business websites.
19. AI lead recovery and booking continuation.
20. Native customer app.

The section keeps the requested bold attribution and existing heading, adds the
review date and a feature-count label derived from the displayed list, and pins
every source link to the reviewed commit above. Nineteen areas have substantial
implementation source and multilingual support remains partial; sixteen have
strong safeguards and four
partial safeguards. These labels describe reviewed source, not passing tests,
production approval or measured feature rankings. No percentage summary is shown.

This refresh incorporates visitor-owned Google/GHL OAuth and booking, customer
website passkeys with required authenticator MFA, and guest Stripe sandbox
checkout. It distinguishes visitor demos from the separate staff/development
integrations. The Google demo defaults off and migration0034 remains unapplied;
configured application migrations0032/0033 were previously applied, which does
not establish successful provider or device acceptance. The owner's GHL hosted
approval/callback problem remains unresolved. Customer web logout still ignores
failed revocation in reviewed source; that limitation remains visible.

The prior 22-feature dataset and seven findings are available in
[the previous assessment source](https://github.com/waqasraza123/hvacline/blob/968f77dc4c15a8eb93c4dfc2408083041d8ea79a/apps/web/src/features/implementation-audit/audit.ts).
The active module retains the twenty displayed assessments and omits the former
production-operations and standalone staff-recovery rows. Missing staff recovery
remains disclosed in the staff-workspace limitations. Provider names and order
do not upgrade any safeguards or acceptance status. Earlier migration0029/0030/
0031 rollout warnings are updated to reflect the configured database's prior
upgrade through0033; live delivery/onboarding/call acceptance is still pending. The
historical findings below retain their original November28 scope and baseline;
this selection does not resolve omitted findings or reassess every former area.

This refresh used source inspection and formatting edits only. No tests, builds,
linters, type checks, migrations, services, live provider or deployment commands
ran. Current rendering/security/runtime acceptance remains **UNVERIFIED**.

## Presentation history

December 4 attribution update: a bold line above the assessment reads
**Code audit conducted by Codex · GPT-6.1 Sol · High reasoning**. The model and
reasoning attribution is supplied by the owner; this presentation edit does not
constitute a new audit, certification or production approval. Rendering remains
UNVERIFIED; owner commands and manual checks are below.

December1 presentation update: the homepage then contained only the
**Feature-by-feature assessment** heading, its short introduction and the22
feature disclosures with implementation/safeguard labels, scope limits and
pinned evidence. The owner requested removing all standalone findings and the
quoted “Confirmed code behavior…” introduction. The wider audit summary,
percentages, inventory and methodology are also omitted so only the requested
assessment remains. The section anchor and feature anchors are retained. This
presentation change does not repair or reassess any of the documented findings.

Historical November29 presentation: the homepage displayed86.4% substantial
implementation (19/22),72.7% strong safeguards (16/22) and27.3% partial/absent
safeguards (6/22), plus snapshot inventory and seven findings. Those summary
blocks are no longer rendered; underlying audit records remain documented below.

## Historical full review — November 28

Historical baseline: `a83c07264783485e36c1f35b46428910cbe1b452`.
The following verdict, inventory and findings describe that earlier review,
not the current top-twenty selection or current migration status.

Substantial implementation exists, but production readiness is not established.
Of 22 assessed areas, 19 have substantial business-flow source, two are partial
(multilingual and production operations), and staff credential recovery is absent.
The separate safeguard assessment gives 16 strong, five partial and one absent.
These are qualitative source assessments, not test results, coverage or a
percentage of production-grade lines. No area received production approval from
this static review.

Risk-based inspection covered application/settings, customer and staff identity,
booking and concurrency, consent/memory, telephony, provider adapters, integration
state, jobs, publication capabilities, native sessions and regression/CI source.
It is not a line-by-line certification or a penetration test. Baseline inventory:
392 Python/TypeScript implementation files (190 backend, 178 web, 16 mobile,
eight shared), 128 test files (69 Python, 56 web, three mobile), 31 migrations.
Counts exclude `*.test.ts`/`*.test.tsx` from implementation and exclude CSS,
assets and documentation. They do not indicate how many tests pass.

Strong means meaningful business logic plus explicit validation, ownership or
consent boundaries, failure handling and relevant regression source. Partial
means a material security, channel, operational or release gap limits the area.
Absent means no implementation of the stated capability was found in reviewed
paths. Feature completeness and safeguard quality are independent: a complete
development workflow can contain strong controls and still be blocked for launch.

## Historical prioritized findings

| ID | Priority / type | Source-supported result | Required next step |
| --- | --- | --- | --- |
| AUD-01 | High / release blocker | API settings reject production browser AI/customer access and enabled Calendar/email/GHL; provider settings reject production telephony/WhatsApp; website service permits development/test. Customer identity resolves the configured development business. | Complete production customer/tenant/provider provisioning and authorization before replacing environment guards. |
| AUD-02 | High / code defect | `completeCustomerLogout` catches rejected revocation, ignores a returned failure status and returns 204 while clearing cookies. Telephone approval rechecks the server session by ID, so local cookie deletion cannot revoke it. | Report unconfirmed revocation and preserve safe retry/revocation. Exercise an active approval while logout fails. |
| AUD-03 | High / release blocker | Stripe settings reject live mode/non-test keys. Catalog/service scope is homeowner maintenance plans and labor. | Retain sandbox labeling; implement/accept the intended live billing scope and business/provider metering separately. |
| AUD-04 | High / evidence gap | Source includes 0029 staff alerts, 0030 onboarding and 0031 phone access. Notes mark them pending; this review did not query a deployed database. | Confirm schema/deployment sequence and execute approved isolated database/provider acceptance. |
| AUD-05 | Medium / scope limitation | Non-English integration is browser/mobile only. Phone/recovery retain English contracts; switching diagnostics are unavailable. Generic published websites return booking=false and memory=false. | Keep channel/capability claims precise and separately implement/accept expansion. |
| AUD-06 | Medium / release blocker | Staff routes expose login/invitation enrollment, with no reviewed password-reset/lost-authenticator recovery. Existing staff credentials cannot be re-enrolled through an invitation. | Implement auditable recovery with identity proof, factor replacement and session revocation. |
| AUD-07 | Medium / evidence gap | CI defines web/Python only. Reviewed manifests contain no browser/device end-to-end suite. Current operational, load, restore, alerting and full retention evidence is absent from this review. | Add mobile CI and browser/device acceptance; define operational targets and provide load/restore/retention evidence. |

Each historical finding and all22 original feature areas carried relevant source
at the baseline commit. Evidence links stay pinned as the repository evolves. Staff
workspace creation itself supports production agencies when the runtime is
production; its independent identity does not remove the customer/voice gates.
Customer MFA recovery exists and must not be confused with missing staff recovery.
Optional memory erasure/expiry filtering and a bounded standalone purge command
exist. Scheduling that command was not established here, and it does not delete
original business transcripts, provider copies or backups. Missing operational
evidence is not proof that external infrastructure is absent.

AUD-02 remains a source-supported failure path, not a reproduced exploit. It is
reported, not repaired by this homepage task. The previously reviewed regression
source expects local-cookie clearance on revocation failure, so a repair must change
the intended behavior and corresponding regression expectations. Staff logout
already refuses to claim confirmed sign-out after a failed upstream request.

## Verification status and owner commands

Rendering, accessibility, security and runtime acceptance of this refresh remain
**UNVERIFIED**. No tests, builds, linters, type checks, migrations,
seeds, readiness/smoke checks, services, provider calls, vulnerability scans or
live website checks ran for this refresh. Source inventory/reads are review
evidence, not execution verification. Publication does not establish successful
deployment or acceptance.

Owner commands from the repository root; none were executed:

```sh
npm run test:web -- src/app/page.test.ts
npm run verify:web
```

For later backend acceptance, after configuring an **isolated disposable**
`TEST_DATABASE_URL` and the existing test environment:

```sh
APP_ENVIRONMENT=test python -m pytest tests/test_browser_spoken_confirmation.py tests/test_settings.py tests/test_external_failures.py
APP_ENVIRONMENT=test python -m pytest tests/database/test_hvac_scheduling.py tests/database/test_customer_mfa.py tests/database/test_customer_memory.py tests/database/test_workspace_onboarding.py tests/database/test_phone_account_access.py tests/database/test_staff_alerts.py
```

Database fixtures downgrade/rebuild the target and remove its contents. Use only
the disposable test database; read `tests/database/conftest.py` before execution.
Do not use the application database. Production migration approval/execution is
a separate operation; this frontend change needs no schema or backend change.

Manual checks for the homepage:

- Open `/` and `/#implementation-audit` at320/390/768/1440px,200% zoom and both
  themes. Confirm the bold attribution appears above the feature-by-feature
  heading, wraps without overflow and remains legible in both themes.
  Confirm the audit contains the attribution, feature-by-feature heading,
  December4 review date, top-twenty label, short introduction and exactly twenty
  feature disclosures, without summary percentages/inventory,
  standalone findings, the quoted introduction or the methodology disclosure.
- Use keyboard and screen reader to open/close feature assessments. Each feature
  must expose implementation, safeguards, production limit and source links
  without client JavaScript. Check focus visibility, wrapping and overflow.
- Confirm sixteen strong/four partial safeguard labels and the twenty areas
  listed above, with ElevenLabs first and integrations before other features.
  Check updated Google/GHL visitor flows, website passkeys and guest Stripe
  copy retains its setup/runtime limits. Confirm every evidence URL points to
  commit968f77dc4c15a8eb93c4dfc2408083041d8ea79a and opens the expected path.
  Private repository access may be required.
- Confirm Voice Chat, guest chat, dashboard, pricing, Google/GHL trials, callback
  dialogs and phone actions retain their behavior. Reading the audit must not start
  provider work.

Broader provider/device/security acceptance is described in the corresponding
feature guides; homepage review alone does not close the audit findings.
