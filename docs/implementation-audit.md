# Implementation and production-readiness audit

Date: November 28, 2026. Baseline:
`a83c07264783485e36c1f35b46428910cbe1b452`.

The requested results are rendered directly on `/`, at
`/#implementation-audit`, between the hero/badges and closing action. The hero
links to the report. Feature definitions, grades, findings and immutable GitHub
evidence links live in
`apps/web/src/features/implementation-audit/audit.ts`; the server-rendered
component uses native disclosure controls and the existing theme tokens.

November 29 presentation update: removed the homepage production-verdict block
and the “Findings that affect launch” heading at the owner's request. Findings
and feature evidence remain. Summary metrics now calculate 86.4% substantial
implementation (19/22), 72.7% strong safeguards (16/22) and 27.3% partial/absent
safeguards (6/22). Percentages use feature-area counts, not code lines, test
coverage or production readiness. The page also displays 392 source files,
128 test files, 31 migrations and seven findings from the audit snapshot.

## Verdict and scope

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

## Prioritized findings

| ID | Priority / type | Source-supported result | Required next step |
| --- | --- | --- | --- |
| AUD-01 | High / release blocker | API settings reject production browser AI/customer access and enabled Calendar/email/GHL; provider settings reject production telephony/WhatsApp; website service permits development/test. Customer identity resolves the configured development business. | Complete production customer/tenant/provider provisioning and authorization before replacing environment guards. |
| AUD-02 | High / code defect | `completeCustomerLogout` catches rejected revocation, ignores a returned failure status and returns 204 while clearing cookies. Telephone approval rechecks the server session by ID, so local cookie deletion cannot revoke it. | Report unconfirmed revocation and preserve safe retry/revocation. Exercise an active approval while logout fails. |
| AUD-03 | High / release blocker | Stripe settings reject live mode/non-test keys. Catalog/service scope is homeowner maintenance plans and labor. | Retain sandbox labeling; implement/accept the intended live billing scope and business/provider metering separately. |
| AUD-04 | High / evidence gap | Source includes 0029 staff alerts, 0030 onboarding and 0031 phone access. Notes mark them pending; this review did not query a deployed database. | Confirm schema/deployment sequence and execute approved isolated database/provider acceptance. |
| AUD-05 | Medium / scope limitation | Non-English integration is browser/mobile only. Phone/recovery retain English contracts; switching diagnostics are unavailable. Generic published websites return booking=false and memory=false. | Keep channel/capability claims precise and separately implement/accept expansion. |
| AUD-06 | Medium / release blocker | Staff routes expose login/invitation enrollment, with no reviewed password-reset/lost-authenticator recovery. Existing staff credentials cannot be re-enrolled through an invitation. | Implement auditable recovery with identity proof, factor replacement and session revocation. |
| AUD-07 | Medium / evidence gap | CI defines web/Python only. Reviewed manifests contain no browser/device end-to-end suite. Current operational, load, restore, alerting and full retention evidence is absent from this review. | Add mobile CI and browser/device acceptance; define operational targets and provide load/restore/retention evidence. |

Each public finding and all 22 feature areas link to relevant source at the
baseline commit. Evidence links stay pinned as the repository evolves. Staff
workspace creation itself supports production agencies when the runtime is
production; its independent identity does not remove the customer/voice gates.
Customer MFA recovery exists and must not be confused with missing staff recovery.
Optional memory erasure/expiry filtering and a bounded standalone purge command
exist. Scheduling that command was not established here, and it does not delete
original business transcripts, provider copies or backups. Missing operational
evidence is not proof that external infrastructure is absent.

AUD-02 is a source-supported failure path, not a reproduced exploit. It is
reported, not repaired by this homepage task. Regression source currently
expects local-cookie clearance on revocation failure, so a repair must change
the intended behavior and corresponding regression expectations. Staff logout
already refuses to claim confirmed sign-out after a failed upstream request.

## Verification status and owner commands

Implementation, rendering, accessibility, security and runtime acceptance remain
**UNVERIFIED**. No tests, builds, formatters, linters, type checks, migrations,
seeds, readiness/smoke checks, services, provider calls, vulnerability scans or
live website checks ran. Source inventory/reads are audit evidence, not execution
verification. Publication does not establish successful deployment or acceptance.

Owner commands from the repository root; none were executed:

```sh
npm run test:web -- src/app/page.test.ts
npm run verify:web
npm run typecheck:mobile
npm run test:mobile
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

- Open `/` and `/#implementation-audit` at 320/390/768/1440px, 200% zoom and both
  themes. Check text wrapping, contrast, badges, focus visibility, overflow and
  floating-launcher clearance.
- Use keyboard and screen reader to open/close findings, feature assessments and
  methodology. AUD-02 starts expanded. Every feature must expose its implementation,
  safeguards, production limit and source links without client JavaScript.
- Confirm 22 areas, 16 strong/five partial/one absent safeguards, seven findings,
  snapshot date/revision and unverified status. Distinguish 19 substantial/two
  partial/one absent implementation from the safeguard totals.
- Confirm percentages show 86.4%, 72.7% and 27.3% with their denominators and
  scope label; inventory shows 392/128/31/seven. Confirm the quoted verdict block
  and “Findings that affect launch” heading are absent; disclosures remain usable.
- Follow representative evidence links, including bracketed Next route paths;
  each must target the baseline revision, not a mutable branch. Private repository
  access may be required; the findings themselves are readable on the homepage.
- Confirm Voice Chat, guest chat, dashboard, pricing, callback dialog and phone
  actions retain their behavior. Reading the audit must not start provider work.

Broader provider/device/security acceptance is described in the corresponding
feature guides; homepage review alone does not close the audit findings.
