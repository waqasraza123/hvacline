from dataclasses import dataclass

from insurance_operations.database.models.approved_faq import (
    AgencyApprovedFaq,
    ApprovedFaqStatus,
)
from insurance_operations.database.models.base import Base
from insurance_operations.database.models.billing import (
    BillingAccount,
    BillingCheckout,
    BillingEvent,
    BillingLabor,
    BillingTopUp,
)
from insurance_operations.database.models.booking_integrations import (
    BookingEmailEvent,
    BookingNotification,
    CalendarAuthorization,
    CalendarBooking,
    CalendarConnection,
)
from insurance_operations.database.models.conversation import (
    ConversationChannel,
    ConversationIntake,
    ConversationIntakeConfirmationReceipt,
    ConversationSession,
)
from insurance_operations.database.models.customer import Customer
from insurance_operations.database.models.customer_account import (
    CustomerAccount,
    CustomerAuthLimit,
    CustomerLoginSession,
)
from insurance_operations.database.models.customer_memory import (
    CustomerMemoryFact,
    CustomerMemoryPairing,
    CustomerMemoryPolicy,
    CustomerMemorySummary,
    CustomerWhatsAppIdentity,
)
from insurance_operations.database.models.customer_mfa import (
    CustomerMfaChallenge,
    CustomerMfaFactor,
    CustomerMfaRecoveryCode,
)
from insurance_operations.database.models.customer_passkey import (
    CustomerPasskey,
    CustomerPasskeyChallenge,
)
from insurance_operations.database.models.ghl import (
    GhlCalendarBooking,
    GhlConnection,
    GhlDelivery,
)
from insurance_operations.database.models.homepage_chat import (
    HomepageChatDailyUsage,
    HomepageChatVisitor,
)
from insurance_operations.database.models.ghl_trial import GhlTrialBooking, GhlTrialDaily, GhlTrialSession
from insurance_operations.database.models.google_trial import (
    GoogleTrialBooking,
    GoogleTrialDaily,
    GoogleTrialSession,
)
from insurance_operations.database.models.hvac import (
    Appointment,
    BusinessSchedule,
    HvacServiceRequest,
)
from insurance_operations.database.models.identity import (
    Agency,
    AgencyMembership,
    AppUser,
)
from insurance_operations.database.models.lead import (
    AgencyLead,
    HandoffContactMethod,
    HandoffRequestKind,
    HandoffStatus,
    LeadHandoffRequest,
    LeadStatus,
    LeadUrgency,
)
from insurance_operations.database.models.operations import (
    AuditEvent,
    IdempotencyRecord,
)
from insurance_operations.database.models.outbound_demo import OutboundDemoCall
from insurance_operations.database.models.outbound_verification import (
    OutboundPhoneVerification,
)
from insurance_operations.database.models.phone_access import CustomerPhoneAccess
from insurance_operations.database.models.receptionist import (
    AgencyReceptionistSettings,
)
from insurance_operations.database.models.recovery import (
    RecoveryAiConnection,
    RecoveryAttempt,
    RecoveryCase,
    RecoveryPermission,
    RecoveryPolicy,
    RecoveryProviderEvent,
    RecoveryGrant,
    RecoveryWebhook,
)
from insurance_operations.database.models.telephony import (
    AgencyCallPolicy,
    AgencyInboundNumber,
    InboundCall,
    InboundCallEvent,
    InboundCallStatus,
    InboundNumberStatus,
)
from insurance_operations.database.models.website import (
    Website,
    WebsiteAgentBinding,
    WebsiteVersion,
)
from insurance_operations.database.models.whatsapp import WhatsAppConversation
from insurance_operations.database.models.staff_alert import StaffAlert, StaffAlertPolicy
from insurance_operations.database.models.workspace import WorkspaceBusiness, WorkspaceCredential, WorkspaceInvitation, WorkspaceLoginLimit, WorkspaceSession


@dataclass(frozen=True)
class TableOwnership:
    module: str
    agency_column: str | None


TABLE_OWNERSHIP = {
    "google_trial_sessions": TableOwnership(module="google_trial", agency_column=None),
    "google_trial_bookings": TableOwnership(module="google_trial", agency_column=None),
    "google_trial_daily": TableOwnership(module="google_trial", agency_column=None),
    "customer_passkeys": TableOwnership(
        module="customer_access", agency_column="agency_id"
    ),
    "customer_passkey_challenges": TableOwnership(
        module="customer_access", agency_column="agency_id"
    ),
    "ghl_trial_sessions": TableOwnership(module="ghl_trial", agency_column=None),
    "ghl_trial_bookings": TableOwnership(module="ghl_trial", agency_column=None),
    "ghl_trial_daily": TableOwnership(module="ghl_trial", agency_column=None),
    "customer_phone_access": TableOwnership(module="phone_access", agency_column="agency_id"),
    "workspace_businesses": TableOwnership(module="workspace", agency_column="agency_id"),
    "workspace_invitations": TableOwnership(module="workspace", agency_column="agency_id"),
    "workspace_credentials": TableOwnership(module="workspace", agency_column=None),
    "workspace_sessions": TableOwnership(module="workspace", agency_column=None),
    "workspace_login_limits": TableOwnership(module="workspace", agency_column=None),
    "staff_alert_policies": TableOwnership(module="notifications", agency_column="agency_id"),
    "staff_alerts": TableOwnership(module="notifications", agency_column="agency_id"),
    "lead_recovery_grants": TableOwnership(module="recovery", agency_column="agency_id"),
    "lead_recovery_webhooks": TableOwnership(module="recovery", agency_column="agency_id"),
    "lead_recovery_policies": TableOwnership(module="recovery", agency_column="agency_id"),
    "lead_recovery_cases": TableOwnership(module="recovery", agency_column="agency_id"),
    "lead_recovery_attempts": TableOwnership(module="recovery", agency_column="agency_id"),
    "lead_recovery_permissions": TableOwnership(module="recovery", agency_column="agency_id"),
    "lead_recovery_ai_connections": TableOwnership(module="recovery", agency_column="agency_id"),
    "lead_recovery_provider_events": TableOwnership(module="recovery", agency_column="agency_id"),
    "ghl_calendar_bookings": TableOwnership(module="ghl", agency_column="agency_id"),
    "ghl_connections": TableOwnership(module="ghl", agency_column="agency_id"),
    "ghl_deliveries": TableOwnership(module="ghl", agency_column="agency_id"),
    "websites": TableOwnership(module="websites", agency_column="agency_id"),
    "website_agent_bindings": TableOwnership(
        module="websites", agency_column="agency_id"
    ),
    "website_versions": TableOwnership(module="websites", agency_column="agency_id"),
    "billing_accounts": TableOwnership(module="billing", agency_column="agency_id"),
    "billing_checkouts": TableOwnership(module="billing", agency_column="agency_id"),
    "billing_events": TableOwnership(module="billing", agency_column="agency_id"),
    "billing_topups": TableOwnership(module="billing", agency_column="agency_id"),
    "billing_labor": TableOwnership(module="billing", agency_column="agency_id"),
    "outbound_phone_verifications": TableOwnership(
        module="telephony", agency_column="agency_id"
    ),
    "outbound_demo_calls": TableOwnership(
        module="telephony", agency_column="agency_id"
    ),
    "homepage_chat_visitors": TableOwnership(
        module="homepage_chat", agency_column="agency_id"
    ),
    "homepage_chat_daily_usage": TableOwnership(
        module="homepage_chat", agency_column="agency_id"
    ),
    "customer_mfa_factors": TableOwnership(
        module="customer_access", agency_column="agency_id"
    ),
    "customer_mfa_challenges": TableOwnership(
        module="customer_access", agency_column="agency_id"
    ),
    "customer_mfa_recovery_codes": TableOwnership(
        module="customer_access", agency_column="agency_id"
    ),
    "customer_memory_policies": TableOwnership(
        module="customer_memory", agency_column="agency_id"
    ),
    "customer_memory_facts": TableOwnership(
        module="customer_memory", agency_column="agency_id"
    ),
    "customer_memory_summaries": TableOwnership(
        module="customer_memory", agency_column="agency_id"
    ),
    "customer_whatsapp_identities": TableOwnership(
        module="customer_memory", agency_column="agency_id"
    ),
    "customer_memory_pairings": TableOwnership(
        module="customer_memory", agency_column="agency_id"
    ),
    "whatsapp_conversations": TableOwnership(
        module="conversations", agency_column="agency_id"
    ),
    "booking_email_events": TableOwnership(module="notifications", agency_column=None),
    "calendar_connections": TableOwnership(module="hvac", agency_column="agency_id"),
    "calendar_authorizations": TableOwnership(module="hvac", agency_column="agency_id"),
    "calendar_bookings": TableOwnership(module="hvac", agency_column="agency_id"),
    "booking_notifications": TableOwnership(
        module="notifications", agency_column="agency_id"
    ),
    "customer_accounts": TableOwnership(
        module="customer_access", agency_column="agency_id"
    ),
    "customer_login_sessions": TableOwnership(
        module="customer_access", agency_column=None
    ),
    "customer_auth_limits": TableOwnership(
        module="customer_access", agency_column=None
    ),
    "business_schedules": TableOwnership(module="hvac", agency_column="agency_id"),
    "hvac_service_requests": TableOwnership(module="hvac", agency_column="agency_id"),
    "hvac_appointments": TableOwnership(module="hvac", agency_column="agency_id"),
    "agencies": TableOwnership(module="identity", agency_column=None),
    "app_users": TableOwnership(module="identity", agency_column=None),
    "agency_memberships": TableOwnership(
        module="identity",
        agency_column="agency_id",
    ),
    "customers": TableOwnership(module="customers", agency_column="agency_id"),
    "conversation_sessions": TableOwnership(
        module="conversations",
        agency_column="agency_id",
    ),
    "conversation_intakes": TableOwnership(
        module="conversations",
        agency_column="agency_id",
    ),
    "conversation_intake_confirmation_receipts": TableOwnership(
        module="conversations",
        agency_column="agency_id",
    ),
    "agency_receptionist_settings": TableOwnership(
        module="receptionist",
        agency_column="agency_id",
    ),
    "agency_approved_faqs": TableOwnership(
        module="approved_faqs",
        agency_column="agency_id",
    ),
    "agency_leads": TableOwnership(module="leads", agency_column="agency_id"),
    "lead_handoff_requests": TableOwnership(
        module="leads",
        agency_column="agency_id",
    ),
    "agency_call_policies": TableOwnership(
        module="telephony",
        agency_column="agency_id",
    ),
    "agency_inbound_numbers": TableOwnership(
        module="telephony",
        agency_column="agency_id",
    ),
    "inbound_calls": TableOwnership(
        module="telephony",
        agency_column="agency_id",
    ),
    "inbound_call_events": TableOwnership(
        module="telephony",
        agency_column="agency_id",
    ),
    "audit_events": TableOwnership(module="audit", agency_column="agency_id"),
    "idempotency_records": TableOwnership(
        module="idempotency",
        agency_column="agency_id",
    ),
}

__all__ = [
    "GoogleTrialBooking",
    "GoogleTrialDaily",
    "GoogleTrialSession",
    "CustomerPasskey",
    "CustomerPasskeyChallenge",
    "GhlTrialBooking",
    "GhlTrialDaily",
    "GhlTrialSession",
    "RecoveryGrant",
    "RecoveryWebhook",
    "RecoveryAiConnection",
    "RecoveryAttempt",
    "RecoveryCase",
    "RecoveryPermission",
    "RecoveryPolicy",
    "RecoveryProviderEvent",
    "GhlCalendarBooking",
    "GhlConnection",
    "GhlDelivery",
    "TABLE_OWNERSHIP",
    "Agency",
    "AgencyApprovedFaq",
    "AgencyCallPolicy",
    "AgencyInboundNumber",
    "AgencyLead",
    "AgencyMembership",
    "AgencyReceptionistSettings",
    "AppUser",
    "Appointment",
    "ApprovedFaqStatus",
    "AuditEvent",
    "Base",
    "BillingAccount",
    "BillingCheckout",
    "BillingEvent",
    "BillingLabor",
    "BillingTopUp",
    "BookingEmailEvent",
    "BookingNotification",
    "BusinessSchedule",
    "CalendarAuthorization",
    "CalendarBooking",
    "CalendarConnection",
    "ConversationChannel",
    "ConversationIntake",
    "ConversationIntakeConfirmationReceipt",
    "ConversationSession",
    "Customer",
    "CustomerAccount",
    "CustomerPhoneAccess",
    "CustomerAuthLimit",
    "CustomerLoginSession",
    "CustomerMemoryFact",
    "CustomerMemoryPairing",
    "CustomerMemoryPolicy",
    "CustomerMemorySummary",
    "CustomerMfaChallenge",
    "CustomerMfaFactor",
    "CustomerMfaRecoveryCode",
    "CustomerWhatsAppIdentity",
    "HandoffContactMethod",
    "HandoffRequestKind",
    "HandoffStatus",
    "HomepageChatDailyUsage",
    "HomepageChatVisitor",
    "HvacServiceRequest",
    "IdempotencyRecord",
    "InboundCall",
    "InboundCallEvent",
    "InboundCallStatus",
    "InboundNumberStatus",
    "LeadHandoffRequest",
    "LeadStatus",
    "LeadUrgency",
    "OutboundDemoCall",
    "OutboundPhoneVerification",
    "StaffAlert",
    "StaffAlertPolicy",
    "WorkspaceBusiness",
    "WorkspaceCredential",
    "WorkspaceInvitation",
    "WorkspaceLoginLimit",
    "WorkspaceSession",
    "TableOwnership",
    "Website",
    "WebsiteAgentBinding",
    "WebsiteVersion",
    "WhatsAppConversation",
]
