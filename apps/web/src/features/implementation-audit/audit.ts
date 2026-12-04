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

export const auditSnapshot = {
  date: "2026-12-04",
  displayDate: "December 4, 2026",
  revision: "968f77dc4c15a8eb93c4dfc2408083041d8ea79a",
  repository: "https://github.com/waqasraza123/hvacline",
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
    explanation:
      "No implementation of the stated capability was found in the reviewed paths.",
  },
};

export const auditedFeatures: readonly AuditedFeature[] = [
  {
    id: "browser-conversations",
    name: "Browser voice, text and guest chat",
    implementation: "Substantial",
    grade: "strong",
    implemented:
      "ElevenLabs WebRTC voice, signed WebSocket text sessions, typed messages, a bounded homepage guest exchange, sign-in continuation and deliberate retry flows.",
    safeguards:
      "Server authorization, owned sessions, duration and concurrency limits, separate microphone consent, readback-based intake confirmation and reserved guest-request quotas.",
    limitation:
      "AI sessions are development-only. Provider configuration and full voice/chat booking acceptance remain unverified at the reviewed revision.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/conversations/service.py",
        label: "Session and intake service",
      },
      {
        path: "apps/web/src/features/conversation/elevenlabs-adapter.tsx",
        label: "Browser transport",
      },
      {
        path: "apps/backend/src/insurance_operations/homepage_chat/service.py",
        label: "Guest exchange and quota reservation",
      },
      {
        path: "tests/test_browser_spoken_confirmation.py",
        label: "Confirmation regression source",
      },
    ],
  },
  {
    id: "ghl",
    name: "GoHighLevel demo, CRM and voice booking",
    implementation: "Substantial",
    grade: "strong",
    implemented:
      "A no-signup visitor demo supports direct or agency approval, account/calendar selection, live availability, one test appointment and a readback receipt. Separate business workflows provide CRM projection and mapped voice booking.",
    safeguards:
      "Browser-bound single-use OAuth state, accessible installed-account checks, encrypted temporary access, explicit confirmation and durable creation intent. Uncertain results block repeat writes; stale account selection refreshes session status.",
    limitation:
      "The reported hosted approval/callback problem remains unresolved. Migration 0032 is applied on the configured application database, but that does not verify OAuth or booking. Business CRM/voice integration retains development identity gates.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/ghl_trial/service.py",
        label: "Visitor approval, booking and reconciliation",
      },
      {
        path: "apps/web/src/features/ghl-trial/client.ts",
        label: "Stale account-selection recovery",
      },
      {
        path: "apps/backend/src/insurance_operations/ghl/booking.py",
        label: "Separate mapped voice booking",
      },
      {
        path: "tests/database/test_ghl_trial.py",
        label: "Visitor isolation and duplicate regression source",
      },
    ],
  },
  {
    id: "google-calendar",
    name: "Google Calendar demo and booking sync",
    implementation: "Substantial",
    grade: "strong",
    implemented:
      "A no-signup visitor demo connects Google, lists owned calendars, finds free 30-minute times and confirms one real test event with a receipt. Staff calendar connection and booking reconciliation remain separate workflows.",
    safeguards:
      "Browser-bound single-use OAuth state, PKCE, encrypted temporary access, ownership and busy-time rechecks, explicit confirmation and a durable event ID. Unknown results permit read-only recovery; success clears credentials.",
    limitation:
      "The visitor demo defaults off and migration 0034 is unapplied. Google OAuth setup, deployment and live acceptance are pending. Busy-time checks cannot reserve against simultaneous external edits; staff integration retains development gates.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/google_trial/service.py",
        label: "Visitor booking and read-only recovery",
      },
      {
        path: "apps/backend/src/insurance_operations/google_trial/provider.py",
        label: "Owned calendars, busy times and event readback",
      },
      {
        path: "apps/backend/src/insurance_operations/hvac/calendar_sync.py",
        label: "Separate staff booking reconciliation",
      },
      {
        path: "tests/database/test_google_trial.py",
        label: "Isolation, duplicate and DST regression source",
      },
      {
        path: "docs/google-calendar-trial.md",
        label: "Setup and unapplied migration",
      },
    ],
  },
  {
    id: "customer-access",
    name: "Customer accounts, passkeys and MFA",
    implementation: "Substantial",
    grade: "partial",
    implemented:
      "Password signup/sign-in, optional website passkeys with device unlock, mandatory authenticator MFA, recovery codes and owned appointment views/actions.",
    safeguards:
      "Passkeys require exact origin, device verification and single-use browser-bound challenges; authenticator MFA still follows. Encrypted factors, session ownership and recovery-version checks protect access.",
    limitation:
      "The customer portal remains development-only. Passkeys require enabled configuration and supported devices; staff/native login is separate. Web logout can still report success without confirmed server revocation.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/customer_access/service.py",
        label: "Customer identity",
      },
      {
        path: "apps/backend/src/insurance_operations/customer_access/passkeys.py",
        label: "Passkey verification and recovery binding",
      },
      {
        path: "apps/backend/src/insurance_operations/customer_access/mfa.py",
        label: "Required authenticator MFA",
      },
      {
        path: "apps/web/src/features/customer/server.ts",
        label: "Cookie and logout behavior",
      },
      {
        path: "tests/database/test_customer_passkeys.py",
        label: "Passkey isolation and replay regression source",
      },
    ],
  },
  {
    id: "scheduling",
    name: "HVAC intake and appointment lifecycle",
    implementation: "Substantial",
    grade: "strong",
    implemented:
      "Service details, service-area checks, actual availability, expiring holds, confirmation, cancellation and atomic rescheduling.",
    safeguards:
      "Schedule locks, fingerprinted idempotency, tenant scoping, hazard restrictions, booking quotas and transactional audit records.",
    limitation:
      "Configured development identity is still required. Concurrency, external conflicts and full customer booking need execution evidence at the reviewed revision.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/hvac/service.py",
        label: "Scheduling lifecycle",
      },
      {
        path: "apps/backend/src/insurance_operations/hvac/locking.py",
        label: "Schedule locking",
      },
      {
        path: "tests/database/test_hvac_scheduling.py",
        label: "Concurrency and recovery regression source",
      },
    ],
  },
  {
    id: "customer-memory",
    name: "Persistent customer memory",
    implementation: "Substantial",
    grade: "strong",
    implemented:
      "Account-owned history summaries, selected facts, corrections, consent withdrawal, erasure, a bounded optional-memory purge command and approved WhatsApp linking.",
    safeguards:
      "Owned confirmed sources, consent revisions, bounded context, expiry filtering and cross-account/tenant rejection.",
    limitation:
      "Purge scheduling is not established by this review. Optional-memory cleanup does not delete original business transcripts or establish retention enforcement for provider copies or backups.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/customer_memory/service.py",
        label: "Memory ownership and consent",
      },
      {
        path: "apps/backend/src/insurance_operations/customer_memory/purge.py",
        label: "Bounded optional-memory cleanup",
      },
      {
        path: "tests/database/test_customer_memory.py",
        label: "Isolation, erasure and retention regression source",
      },
    ],
  },
  {
    id: "languages",
    name: "Multilingual voice",
    implementation: "Partial",
    grade: "partial",
    implemented:
      "Seven language definitions, per-channel presets, language selection, provider evidence checks and localized confirmation readbacks.",
    safeguards:
      "Availability requires matching agent/business evidence and reviewed presets; unsupported channel/language combinations are not advertised as available.",
    limitation:
      "Non-English integration is limited to browser/mobile. Phone/recovery retain English contracts. Server-authoritative switching metrics and fluency/translation accuracy measurement are unavailable.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/voice_languages.py",
        label: "Capability registry and explicit limits",
      },
      {
        path: "tests/test_multilingual_confirmation.py",
        label: "Localized confirmation regression source",
      },
    ],
  },
  {
    id: "inbound-phone",
    name: "Inbound phone and SIP reception",
    implementation: "Substantial",
    grade: "strong",
    implemented:
      "Twilio and Telnyx SIP integration paths, provider events, phone intake/booking tools, transfer and callback state.",
    safeguards:
      "Webhook validation, bound call/session context, replay-aware events, explicit booking confirmation and bounded call configuration.",
    limitation:
      "Provider integration rejects production mode. Carrier routing, real call quality, transfers and hosted tools require separate live acceptance.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/telephony/ingress.py",
        label: "Provider ingress",
      },
      {
        path: "apps/backend/src/insurance_operations/telephony/phone_service.py",
        label: "Bound phone tools",
      },
      {
        path: "apps/backend/src/insurance_operations/telephony/settings.py",
        label: "Development restriction",
      },
      {
        path: "tests/database/test_phone_receptionist_flow.py",
        label: "Phone-flow regression source",
      },
    ],
  },
  {
    id: "dashboard",
    name: "Operations dashboard and staff follow-up",
    implementation: "Substantial",
    grade: "partial",
    implemented:
      "Canonical dashboard URLs, navigation, queues, calls, scheduling views, follow-up filters and versioned status transitions.",
    safeguards:
      "Explicit read-only sample mode, guarded writes, tenant-scoped API records and audited follow-up state changes.",
    limitation:
      "The public dashboard starts with fictional records. Its connected mode still uses a shared development administrator token, separate from staff workspace sessions; loaded-queue totals are not platform usage analytics.",
    evidence: [
      {
        path: "apps/web/src/features/operations/workspace.tsx",
        label: "Demo and connected modes",
      },
      {
        path: "apps/web/src/features/operations/dashboard-demo.tsx",
        label: "Fictional records",
      },
      {
        path: "apps/backend/src/insurance_operations/leads/service.py",
        label: "Follow-up transitions",
      },
      {
        path: "apps/web/src/features/operations/follow-up.test.tsx",
        label: "Follow-up regression source",
      },
    ],
  },
  {
    id: "billing",
    name: "Stripe sandbox checkout and maintenance billing",
    implementation: "Substantial",
    grade: "strong",
    implemented:
      "Anonymous sandbox subscription checkout without signup, plus signed-in maintenance subscriptions, billing history, portal access, labor records and extra-hours checkout.",
    safeguards:
      "Explicit price acceptance, constrained redirects, separate guest idempotency keys, owned account billing and deduplicated webhooks. Live mode, live keys and live events are rejected.",
    limitation:
      "Payments remain sandbox-only. Guest tests create Stripe test subscriptions without crediting application account hours; guest retry state is held in the browser tab. Live billing and provider-cost metering remain outside this implementation.",
    evidence: [
      {
        path: "apps/backend/src/insurance_operations/billing/settings.py",
        label: "Mandatory Stripe test mode",
      },
      {
        path: "apps/backend/src/insurance_operations/billing/routes.py",
        label: "Guest and authenticated billing routes",
      },
      {
        path: "apps/backend/src/insurance_operations/billing/service.py",
        label: "Billing lifecycle",
      },
      {
        path: "apps/web/src/features/billing/guest-checkout.tsx",
        label: "Guest consent and bounded retries",
      },
      {
        path: "tests/database/test_billing.py",
        label: "Billing regression source",
      },
    ],
  },
];

export function auditSourceUrl(path: string): string {
  return `${auditSnapshot.repository}/blob/${auditSnapshot.revision}/${path
    .split("/")
    .map(encodeURIComponent)
    .join("/")}`;
}
