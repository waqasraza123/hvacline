export type AuditEvidence = Readonly<{
  path: string;
  label: string;
}>;

export type SourceGrade = "strong" | "partial" | "absent";

export type AuditedFeature = Readonly<{
  id: string;
  name: string;
  implementation: "Substantial" | "Partial" | "Absent";
  grade: SourceGrade;
  implemented: string;
  safeguards: string;
  limitation: string;
  evidence: readonly AuditEvidence[];
}>;

export type AuditFinding = Readonly<{
  id: string;
  priority: "High" | "Medium";
  kind: "Release blocker" | "Code defect" | "Scope limitation" | "Evidence gap";
  title: string;
  detail: string;
  action: string;
  evidence: readonly AuditEvidence[];
}>;

export const auditSnapshot = {
  date: "2026-11-28",
  displayDate: "November 28, 2026",
  revision: "a83c07264783485e36c1f35b46428910cbe1b452",
  repository: "https://github.com/waqasraza123/hvacline",
  sourceFiles: 392,
  testFiles: 128,
  migrations: 31,
} as const;

export const sourceGrades: Readonly<
  Record<SourceGrade, Readonly<{ label: string; explanation: string }>>
> = {
  strong: {
    label: "Strong safeguards",
    explanation:
      "Substantial business logic with explicit validation, ownership or consent controls, failure handling and relevant regression source. Execution is unverified.",
  },
  partial: {
    label: "Partial safeguards",
    explanation:
      "Business-flow source exists, but a material security, channel, operational or release gap limits the assessment.",
  },
  absent: {
    label: "Not implemented",
    explanation: "No implementation of the stated capability was found in the reviewed paths.",
  },
};

export const auditedFeatures: readonly AuditedFeature[] = [
  {
    id: "browser-conversations",
    name: "Browser voice, text and guest chat",
    implementation: "Substantial",
    grade: "strong",
    implemented: "ElevenLabs WebRTC voice, signed WebSocket text sessions, typed messages, a bounded homepage guest exchange, sign-in continuation and deliberate retry flows.",
    safeguards: "Server authorization, owned sessions, duration and concurrency limits, separate microphone consent, readback-based intake confirmation and reserved guest-request quotas.",
    limitation: "AI sessions are development-only. Live connection stability, provider settings and user acceptance are not established by this audit.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/conversations/service.py", label: "Session and intake service" },
      { path: "apps/web/src/features/conversation/elevenlabs-adapter.tsx", label: "Browser transport" },
      { path: "apps/backend/src/insurance_operations/homepage_chat/service.py", label: "Guest exchange and quota reservation" },
      { path: "tests/test_browser_spoken_confirmation.py", label: "Confirmation regression source" },
    ],
  },
  {
    id: "scheduling",
    name: "HVAC intake and appointment lifecycle",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Service details, service-area checks, actual availability, expiring holds, confirmation, cancellation and atomic rescheduling.",
    safeguards: "Schedule locks, fingerprinted idempotency, tenant scoping, hazard restrictions, booking quotas and transactional audit records.",
    limitation: "Configured development identity is still required. Concurrency, external conflicts and full customer booking need execution evidence at the audited revision.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/hvac/service.py", label: "Scheduling lifecycle" },
      { path: "apps/backend/src/insurance_operations/hvac/locking.py", label: "Schedule locking" },
      { path: "tests/database/test_hvac_scheduling.py", label: "Concurrency and recovery regression source" },
    ],
  },
  {
    id: "customer-access",
    name: "Customer accounts, MFA and appointments",
    implementation: "Substantial",
    grade: "partial",
    implemented: "Password signup/sign-in, mandatory authenticator enrollment, customer recovery codes, sessions and owned appointment views/actions.",
    safeguards: "Password hashing, encrypted MFA factors, replay controls, throttles, hashed session tokens and HttpOnly browser cookies.",
    limitation: "The customer portal is development-only and bound to one configured business. Web logout can report success without server revocation (AUD-02). Customer MFA recovery does not provide staff recovery.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/customer_access/service.py", label: "Customer identity" },
      { path: "apps/backend/src/insurance_operations/customer_access/mfa.py", label: "MFA lifecycle" },
      { path: "apps/web/src/features/customer/server.ts", label: "Cookie and logout behavior" },
      { path: "tests/database/test_customer_mfa.py", label: "MFA regression source" },
    ],
  },
  {
    id: "customer-memory",
    name: "Persistent customer memory",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Account-owned history summaries, selected facts, corrections, consent withdrawal, erasure, a bounded optional-memory purge command and approved WhatsApp linking.",
    safeguards: "Owned confirmed sources, consent revisions, bounded context, expiry filtering and cross-account/tenant rejection.",
    limitation: "Purge scheduling is not established by this review. Optional-memory cleanup does not delete original business transcripts or establish retention enforcement for provider copies or backups.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/customer_memory/service.py", label: "Memory ownership and consent" },
      { path: "apps/backend/src/insurance_operations/customer_memory/purge.py", label: "Bounded optional-memory cleanup" },
      { path: "tests/database/test_customer_memory.py", label: "Isolation, erasure and retention regression source" },
    ],
  },
  {
    id: "knowledge",
    name: "Approved knowledge and receptionist settings",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Editable business profile, greeting, handoff guidance, approved FAQs, question variations and controlled lookup.",
    safeguards: "Tenant-owned records, optimistic versions, audit events, active-answer filtering and ambiguity thresholds instead of invented answers.",
    limitation: "The main dashboard management path uses the development administrator gate. Provider prompt adherence needs live acceptance.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/approved_faqs/service.py", label: "Knowledge management and matching" },
      { path: "apps/backend/src/insurance_operations/receptionist/service.py", label: "Receptionist configuration" },
      { path: "tests/test_approved_faq_matching.py", label: "Matching regression source" },
    ],
  },
  {
    id: "inbound-phone",
    name: "Inbound phone and SIP reception",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Twilio and Telnyx SIP integration paths, provider events, phone intake/booking tools, transfer and callback state.",
    safeguards: "Webhook validation, bound call/session context, replay-aware events, explicit booking confirmation and bounded call configuration.",
    limitation: "Provider integration rejects production mode. Carrier routing, real call quality, transfers and hosted tools require separate live acceptance.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/telephony/ingress.py", label: "Provider ingress" },
      { path: "apps/backend/src/insurance_operations/telephony/phone_service.py", label: "Bound phone tools" },
      { path: "apps/backend/src/insurance_operations/telephony/settings.py", label: "Development restriction" },
      { path: "tests/database/test_phone_receptionist_flow.py", label: "Phone-flow regression source" },
    ],
  },
  {
    id: "outbound-phone",
    name: "Outbound demonstration calls and SMS verification",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Reviewed call requests, Telnyx verification, destination policies, dedicated outbound agent, receipts and optional transfer configuration.",
    safeguards: "Consent and number policies, quotas, idempotent attempts, unknown-outcome handling and acceptance flags before website calling.",
    limitation: "This is development demonstration calling, not a general production dialer. Carrier permissions and real outbound/transfer acceptance are external prerequisites.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/telephony/outbound/service.py", label: "Outbound attempts" },
      { path: "apps/backend/src/insurance_operations/telephony/outbound/verification.py", label: "Phone verification" },
      { path: "apps/backend/src/insurance_operations/telephony/outbound/settings.py", label: "Destination and activation gates" },
      { path: "tests/database/test_outbound_demo_calls.py", label: "Outbound regression source" },
    ],
  },
  {
    id: "whatsapp",
    name: "WhatsApp inbound voice",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Provider-bound WhatsApp conversations, initialization, tool access, post-call handling and optional approved account-memory linking.",
    safeguards: "Separate integration secrets, agency/actor binding, privacy prerequisites and fresh account-link/consent checks.",
    limitation: "Enabled configuration requires the development environment. Business/provider enablement and end-to-end WhatsApp call acceptance are unverified here.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/whatsapp/service.py", label: "WhatsApp lifecycle" },
      { path: "apps/backend/src/insurance_operations/whatsapp/settings.py", label: "Configuration and development gate" },
      { path: "tests/database/test_whatsapp_calling.py", label: "WhatsApp regression source" },
    ],
  },
  {
    id: "dashboard",
    name: "Operations dashboard and staff follow-up",
    implementation: "Substantial",
    grade: "partial",
    implemented: "Canonical dashboard URLs, navigation, queues, calls, scheduling views, follow-up filters and versioned status transitions.",
    safeguards: "Explicit read-only sample mode, guarded writes, tenant-scoped API records and audited follow-up state changes.",
    limitation: "The public dashboard starts with fictional records. Its connected mode still uses a shared development administrator token, separate from staff workspace sessions; loaded-queue totals are not platform usage analytics.",
    evidence: [
      { path: "apps/web/src/features/operations/workspace.tsx", label: "Demo and connected modes" },
      { path: "apps/web/src/features/operations/dashboard-demo.tsx", label: "Fictional records" },
      { path: "apps/backend/src/insurance_operations/leads/service.py", label: "Follow-up transitions" },
      { path: "apps/web/src/features/operations/follow-up.test.tsx", label: "Follow-up regression source" },
    ],
  },
  {
    id: "staff-workspace",
    name: "Business onboarding and staff roles",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Owner-created businesses, expiring invitations, password plus TOTP sign-in, business selection and Owner/Admin/Staff permissions.",
    safeguards: "Independent portal cookies/secrets, hashed sessions, invitation replay prevention, fresh membership checks and serialized last-owner protection.",
    limitation: "Business creation supports development or production agencies according to the runtime environment, but does not replace the separate development-only customer/voice identity. Provider/agent provisioning and invitation email are separate; migration 0030 needs rollout evidence. Staff recovery is absent.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/workspace/access.py", label: "Staff identity and roles" },
      { path: "apps/backend/src/insurance_operations/workspace/business.py", label: "Business and invitation lifecycle" },
      { path: "tests/database/test_workspace_onboarding.py", label: "Role and concurrency regression source" },
    ],
  },
  {
    id: "phone-access",
    name: "Browser-approved telephone account access",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Signed-in call review, explicit approval/revocation, owned upcoming appointment reads and separately approved bounded memory.",
    safeguards: "Fresh session/MFA/user/business checks on every read, short-lived call binding, approval throttles and composite ownership constraints. Caller ID grants no access.",
    limitation: "Development-only, read-only account access; no telephone appointment/account mutations. Migration 0031 and hosted tool setup need acceptance. Failed web logout can leave approval valid until another revocation or expiry.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/phone_access/service.py", label: "Call approval and per-read authorization" },
      { path: "apps/backend/src/insurance_operations/database/models/phone_access.py", label: "Ownership constraints" },
      { path: "tests/database/test_phone_account_access.py", label: "Isolation and revocation regression source" },
    ],
  },
  {
    id: "google-calendar",
    name: "Google Calendar connection and reconciliation",
    implementation: "Substantial",
    grade: "strong",
    implemented: "OAuth connection, external availability checks, event binding, reconciliation and external conflict recovery.",
    safeguards: "Expiring browser-bound authorization, encrypted tokens, schedule locking, durable event identity and fail-closed conflict handling.",
    limitation: "Integration settings reject production mode. Actual OAuth, provider permissions, conflict recovery and scheduled job execution need acceptance.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/hvac/google_connection.py", label: "Google authorization" },
      { path: "apps/backend/src/insurance_operations/hvac/calendar_sync.py", label: "External booking reconciliation" },
      { path: "tests/database/test_hvac_scheduling.py", label: "OAuth and lost-response regression source" },
    ],
  },
  {
    id: "email",
    name: "Booking emails, reminders and staff alerts",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Durable booking/reminder work, per-business staff recipients, handoff/hazard alerts, bounded delivery and Resend receipt projection.",
    safeguards: "Transactional capture, stable delivery keys, retry bounds, cancellation suppression, recipient policy and signed replay-aware delivery events.",
    limitation: "Delivery flags default off and reject production mode. Staff alert migration 0029, worker scheduling and actual delivery/bounce acceptance are not established here.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/notifications/booking.py", label: "Booking delivery" },
      { path: "apps/backend/src/insurance_operations/notifications/staff_alerts.py", label: "Staff delivery policy and jobs" },
      { path: "apps/backend/src/insurance_operations/notifications/email_events.py", label: "Signed delivery receipts" },
      { path: "tests/database/test_staff_alerts.py", label: "Staff alert regression source" },
    ],
  },
  {
    id: "ghl",
    name: "GoHighLevel CRM and voice booking",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Scoped connection, CRM projections, mapped calendars, availability checks, booking and durable status/review workflows.",
    safeguards: "Encrypted integration token, location scoping, provider-conflict guards and explicit unresolved outcomes that block unsafe appointment changes.",
    limitation: "Development identity remains required. Unresolved bookings require staff review; live sync and provider acceptance are not proven by the public demo.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/ghl/service.py", label: "CRM connection and projection" },
      { path: "apps/backend/src/insurance_operations/ghl/booking.py", label: "GHL booking and unknown outcomes" },
      { path: "tests/database/test_ghl_voice_booking.py", label: "Voice booking regression source" },
    ],
  },
  {
    id: "websites",
    name: "Configurable business websites",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Template rendering, validated editing, saved drafts, immutable published versions, restoration, scoped agent/FAQ bindings and lead capture.",
    safeguards: "Tenant ownership, optimistic versions, explicit publishing, authorized agent bindings and capability checks against the active published version.",
    limitation: "Website service allows development/test only. Generic published websites explicitly disable booking and memory; HVAC booking is a separate workflow.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/websites/service.py", label: "Publishing and declared capabilities" },
      { path: "apps/backend/src/insurance_operations/websites/guards.py", label: "Published-version capability guards" },
      { path: "tests/database/test_websites.py", label: "Website regression source" },
    ],
  },
  {
    id: "recovery",
    name: "AI lead recovery and booking continuation",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Prospective recovery candidates, staff review, AI draft assistance, SMS/voice attempts, replies, expiring continuation grants and attributed booking.",
    safeguards: "Hazard/staff-attention suppression, permission checks, bounded attempts, opt-out handling, encrypted grants and restricted AI network destinations.",
    limitation: "Recovery transport retains development identity gates and separate activation/compliance prerequisites. Runtime delivery, attribution and provider behavior need acceptance.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/recovery/domain.py", label: "Eligibility and suppression" },
      { path: "apps/backend/src/insurance_operations/recovery/delivery_jobs.py", label: "Delivery and outcome reconciliation" },
      { path: "apps/backend/src/insurance_operations/recovery/ai.py", label: "AI destination restrictions" },
      { path: "tests/database/test_recovery_delivery.py", label: "Recovery regression source" },
    ],
  },
  {
    id: "billing",
    name: "Maintenance subscriptions and labor accounting",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Stripe checkout/portal, subscription event projection, maintenance plans, labor records and top-up flows.",
    safeguards: "Owned billing accounts, constrained Stripe redirects, event deduplication and explicit test-key/live-mode restrictions.",
    limitation: "Stripe live mode is explicitly rejected. This is homeowner maintenance billing, not completed SaaS subscription billing or per-provider cost metering.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/billing/settings.py", label: "Mandatory Stripe test mode" },
      { path: "apps/backend/src/insurance_operations/billing/service.py", label: "Billing lifecycle" },
      { path: "tests/database/test_billing.py", label: "Billing regression source" },
    ],
  },
  {
    id: "languages",
    name: "Multilingual voice",
    implementation: "Partial",
    grade: "partial",
    implemented: "Seven language definitions, per-channel presets, language selection, provider evidence checks and localized confirmation readbacks.",
    safeguards: "Availability requires matching agent/business evidence and reviewed presets; unsupported channel/language combinations are not advertised as available.",
    limitation: "Non-English integration is limited to browser/mobile. Phone/recovery retain English contracts. Server-authoritative switching metrics and fluency/translation accuracy measurement are unavailable.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/voice_languages.py", label: "Capability registry and explicit limits" },
      { path: "tests/test_multilingual_confirmation.py", label: "Localized confirmation regression source" },
    ],
  },
  {
    id: "mobile",
    name: "Native customer app",
    implementation: "Substantial",
    grade: "partial",
    implemented: "Expo/React Native sign-in and MFA, text/voice booking, appointments and account views using shared customer contracts.",
    safeguards: "Device-only secure session storage, expiry/revalidation, serialized persistence and explicit server sign-out outcome.",
    limitation: "The shared customer backend remains development-only. Three mobile test files exist, but CI has no mobile job; native builds, real-device audio and store distribution are unverified here.",
    evidence: [
      { path: "apps/mobile/src/lib/session.tsx", label: "Native session storage and lifecycle" },
      { path: "apps/mobile/src/features/use-booking.ts", label: "Native booking flow" },
      { path: "apps/mobile/src/features/reschedule.test.ts", label: "Mobile regression source" },
      { path: ".github/workflows/ci.yml", label: "CI coverage boundary" },
    ],
  },
  {
    id: "notifications",
    name: "Shared external provider error notifications",
    implementation: "Substantial",
    grade: "strong",
    implemented: "Sanitized provider/category failures, HTTP/proxy propagation and Sonner notifications for supported interactive and saved-status flows.",
    safeguards: "Request-local bounded collection, allowlisted public metadata, deduplication, bounded response inspection and separation from ordinary application errors.",
    limitation: "No live balance lookup or browser push channel for background workers. Cross-provider runtime and accessibility acceptance remain unverified.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/external_failures.py", label: "Sanitized failure collection" },
      { path: "apps/web/src/lib/external-failure-toast.ts", label: "Shared browser notification" },
      { path: "tests/test_external_failures.py", label: "Provider regression source" },
      { path: "apps/web/src/lib/external-failures.test.ts", label: "Web failure regression source" },
    ],
  },
  {
    id: "operations",
    name: "Production operations and release assurance",
    implementation: "Partial",
    grade: "partial",
    implemented: "Health/readiness routes, correlation IDs, bounded database pools, durable job processing, deployment configuration and web/Python CI definitions.",
    safeguards: "Job advisory locks, statement/deadline limits, durable retries, isolated database-test configuration and production database SSL requirements.",
    limitation: "No current-revision execution evidence was collected. Source does not establish production SLOs, alerting, restore drills, load capacity, physical retention automation or provider usage/cost reporting. No mobile CI job is configured.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/application.py", label: "API middleware and health endpoints" },
      { path: "apps/backend/src/insurance_operations/booking_jobs.py", label: "Bounded durable work" },
      { path: "apps/backend/src/insurance_operations/job_execution.py", label: "Job resource limits" },
      { path: ".github/workflows/ci.yml", label: "Defined CI checks" },
    ],
  },
  {
    id: "staff-recovery",
    name: "Staff password and lost-authenticator recovery",
    implementation: "Absent",
    grade: "absent",
    implemented: "No staff password-reset or lost-authenticator recovery flow was found. Customer MFA recovery codes belong to the separate customer identity system.",
    safeguards: "No implemented staff recovery flow can be assessed. Invitation enrollment is not recovery for an existing staff credential.",
    limitation: "A staff member who loses the password or authenticator has no reviewed self-service recovery path. Define identity proof, revocation and auditable recovery before staff launch.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/workspace/routes.py", label: "Available staff authentication routes" },
      { path: "apps/backend/src/insurance_operations/workspace/business.py", label: "Existing-credential enrollment restriction" },
      { path: "apps/backend/src/insurance_operations/customer_access/routes.py", label: "Separate customer recovery route" },
    ],
  },
];

export const auditFindings: readonly AuditFinding[] = [
  {
    id: "AUD-01",
    priority: "High",
    kind: "Release blocker",
    title: "Core product paths cannot run in production mode",
    detail: "Browser AI, customer access, telephony, WhatsApp, Calendar/email and GHL retain explicit development restrictions; website service allows development/test. Staff onboarding does not replace the configured customer actor or provision providers. These are intentional safety boundaries, but block a production SaaS claim.",
    action: "Complete production tenant/customer identity and provider provisioning, then deliberately replace the gates with reviewed authorization. Simply deleting the guards is not a production implementation.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/settings.py", label: "API and integration environment guards" },
      { path: "apps/backend/src/insurance_operations/customer_access/service.py", label: "Configured development business" },
      { path: "apps/backend/src/insurance_operations/workspace/business.py", label: "Environment-specific business creation" },
    ],
  },
  {
    id: "AUD-02",
    priority: "High",
    kind: "Code defect",
    title: "Customer web logout hides failed server revocation",
    detail: "completeCustomerLogout discards rejected revocation requests and does not inspect a returned failure status, then clears cookies and returns HTTP 204. The server session can remain valid. A linked telephone approval checks that server session and may remain usable until explicit revocation or its own short expiry. This is a source-supported failure path, not a reproduced exploit.",
    action: "Distinguish local sign-out from confirmed server revocation, retain a safe retry/revocation path and add failure-response plus active-call regression cases. Staff logout already reports unconfirmed revocation.",
    evidence: [
      { path: "apps/web/src/features/customer/server.ts", label: "Unconditional logout success" },
      { path: "apps/web/src/app/api/account/[action]/route.ts", label: "Logout caller" },
      { path: "apps/backend/src/insurance_operations/phone_access/service.py", label: "Server-session approval checks" },
      { path: "apps/web/src/features/workspace/proxy.ts", label: "Stricter staff sign-out handling" },
    ],
  },
  {
    id: "AUD-03",
    priority: "High",
    kind: "Release blocker",
    title: "Payment implementation is explicitly sandbox-only",
    detail: "Billing settings reject live mode and non-test Stripe secret keys. The implemented product is homeowner maintenance plans/labor, not a complete business SaaS billing and provider-cost platform.",
    action: "Keep sandbox labeling. Implement and accept the intended live billing scope before claiming live paid subscriptions or production revenue readiness.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/billing/settings.py", label: "Live-mode rejection" },
      { path: "apps/backend/src/insurance_operations/billing/catalog.py", label: "Actual plan scope" },
    ],
  },
  {
    id: "AUD-04",
    priority: "High",
    kind: "Evidence gap",
    title: "Current rollout and runtime acceptance are not established",
    detail: "Source contains 31 migration files, including staff alerts (0029), staff onboarding (0030) and telephone access (0031). Project notes mark these three pending, but no database or deployment was queried in this review. Existing historical passes do not prove the audited revision works.",
    action: "Confirm migration state and deployment order, then execute owner-approved checks against an isolated test database and accept the complete configured customer/provider flows.",
    evidence: [
      { path: "migrations/versions/20261126_0029_staff_alerts.py", label: "Staff alert migration" },
      { path: "migrations/versions/20261126_0030_workspace_onboarding.py", label: "Staff workspace migration" },
      { path: "migrations/versions/20261126_0031_phone_account_access.py", label: "Telephone access migration" },
      { path: "tests/database/conftest.py", label: "Disposable database test lifecycle" },
    ],
  },
  {
    id: "AUD-05",
    priority: "Medium",
    kind: "Scope limitation",
    title: "Language and website capabilities have narrower scope",
    detail: "Non-English voice integration is browser/mobile only; phone and recovery retain English contracts. The multilingual registry returns unavailable switching diagnostics. Generic published websites explicitly expose booking=false and memory=false.",
    action: "Describe supported channels precisely. Add the missing channel integrations and measured acceptance before expanding capability claims.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/voice_languages.py", label: "Channel and diagnostics limits" },
      { path: "apps/backend/src/insurance_operations/websites/service.py", label: "Published website capabilities" },
    ],
  },
  {
    id: "AUD-06",
    priority: "Medium",
    kind: "Release blocker",
    title: "Staff credential recovery is missing",
    detail: "Reviewed staff routes implement login and invitation enrollment but no password-reset or lost-authenticator recovery. Enrollment rejects an existing staff credential. The customer recovery endpoint cannot recover staff accounts.",
    action: "Define and implement auditable staff recovery with identity proof, factor replacement and session revocation, then exercise lockout and abuse cases.",
    evidence: [
      { path: "apps/backend/src/insurance_operations/workspace/routes.py", label: "Staff authentication surface" },
      { path: "apps/backend/src/insurance_operations/workspace/business.py", label: "Enrollment lifecycle" },
    ],
  },
  {
    id: "AUD-07",
    priority: "Medium",
    kind: "Evidence gap",
    title: "Test files and deployment configuration do not establish operational readiness",
    detail: "CI defines web/Python checks, with no mobile job or configured browser/device end-to-end suite found in the reviewed manifests. Logs, readiness, job retries, memory expiry filters and a bounded optional-memory purge command exist; production alerting/SLOs, backup restore evidence, load results and complete scheduled data-retention enforcement are not established by reviewed source.",
    action: "Add mobile CI and browser/device acceptance, define operational ownership and service targets, and provide load, restore and retention evidence. Do not interpret the source-file or test-file counts as coverage or a production percentage.",
    evidence: [
      { path: ".github/workflows/ci.yml", label: "Current pipeline" },
      { path: "apps/mobile/package.json", label: "Native test/build commands" },
      { path: "apps/backend/src/insurance_operations/worker.py", label: "Worker operations boundary" },
      { path: "apps/backend/src/insurance_operations/customer_memory/service.py", label: "Optional-memory retention scope" },
    ],
  },
];

export function auditSourceUrl(path: string): string {
  return `${auditSnapshot.repository}/blob/${auditSnapshot.revision}/${path
    .split("/")
    .map(encodeURIComponent)
    .join("/")}`;
}
