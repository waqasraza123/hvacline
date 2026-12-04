from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from insurance_operations.database.models import TABLE_OWNERSHIP, Base

EXPECTED_OWNERSHIP = {
    "google_trial_sessions": ("google_trial", None),
    "google_trial_bookings": ("google_trial", None),
    "google_trial_daily": ("google_trial", None),
    "customer_passkeys": ("customer_access", "agency_id"),
    "customer_passkey_challenges": ("customer_access", "agency_id"),
    "ghl_trial_sessions": ("ghl_trial", None),
    "ghl_trial_bookings": ("ghl_trial", None),
    "ghl_trial_daily": ("ghl_trial", None),
    "customer_phone_access": ("phone_access", "agency_id"),
    "workspace_businesses": ("workspace", "agency_id"),
    "workspace_invitations": ("workspace", "agency_id"),
    "workspace_credentials": ("workspace", None),
    "workspace_sessions": ("workspace", None),
    "workspace_login_limits": ("workspace", None),
    "lead_recovery_grants": ("recovery", "agency_id"),
    "lead_recovery_webhooks": ("recovery", "agency_id"),
    "lead_recovery_cases": ("recovery", "agency_id"),
    "lead_recovery_attempts": ("recovery", "agency_id"),
    "lead_recovery_policies": ("recovery", "agency_id"),
    "lead_recovery_permissions": ("recovery", "agency_id"),
    "lead_recovery_ai_connections": ("recovery", "agency_id"),
    "lead_recovery_provider_events": ("recovery", "agency_id"),
    "ghl_calendar_bookings": ("ghl", "agency_id"),
    "ghl_connections": ("ghl", "agency_id"),
    "ghl_deliveries": ("ghl", "agency_id"),
    "websites": ("websites", "agency_id"),
    "website_versions": ("websites", "agency_id"),
    "website_agent_bindings": ("websites", "agency_id"),
    "billing_accounts": ("billing", "agency_id"),
    "billing_checkouts": ("billing", "agency_id"),
    "billing_events": ("billing", "agency_id"),
    "billing_topups": ("billing", "agency_id"),
    "billing_labor": ("billing", "agency_id"),
    "outbound_phone_verifications": ("telephony", "agency_id"),
    "outbound_demo_calls": ("telephony", "agency_id"),
    "homepage_chat_visitors": ("homepage_chat", "agency_id"),
    "homepage_chat_daily_usage": ("homepage_chat", "agency_id"),
    "customer_mfa_factors": ("customer_access", "agency_id"),
    "customer_mfa_challenges": ("customer_access", "agency_id"),
    "customer_mfa_recovery_codes": ("customer_access", "agency_id"),
    "customer_memory_policies": ("customer_memory", "agency_id"),
    "customer_memory_facts": ("customer_memory", "agency_id"),
    "customer_memory_summaries": ("customer_memory", "agency_id"),
    "customer_whatsapp_identities": ("customer_memory", "agency_id"),
    "customer_memory_pairings": ("customer_memory", "agency_id"),
    "whatsapp_conversations": ("conversations", "agency_id"),
    "calendar_connections": ("hvac", "agency_id"),
    "calendar_authorizations": ("hvac", "agency_id"),
    "calendar_bookings": ("hvac", "agency_id"),
    "booking_notifications": ("notifications", "agency_id"),
    "staff_alerts": ("notifications", "agency_id"),
    "staff_alert_policies": ("notifications", "agency_id"),
    "booking_email_events": ("notifications", None),
    "customer_accounts": ("customer_access", "agency_id"),
    "customer_login_sessions": ("customer_access", None),
    "customer_auth_limits": ("customer_access", None),
    "business_schedules": ("hvac", "agency_id"),
    "hvac_service_requests": ("hvac", "agency_id"),
    "hvac_appointments": ("hvac", "agency_id"),
    "agencies": ("identity", None),
    "app_users": ("identity", None),
    "agency_memberships": ("identity", "agency_id"),
    "customers": ("customers", "agency_id"),
    "conversation_sessions": ("conversations", "agency_id"),
    "conversation_intakes": ("conversations", "agency_id"),
    "conversation_intake_confirmation_receipts": (
        "conversations",
        "agency_id",
    ),
    "agency_receptionist_settings": ("receptionist", "agency_id"),
    "agency_approved_faqs": ("approved_faqs", "agency_id"),
    "agency_leads": ("leads", "agency_id"),
    "lead_handoff_requests": ("leads", "agency_id"),
    "agency_call_policies": ("telephony", "agency_id"),
    "agency_inbound_numbers": ("telephony", "agency_id"),
    "inbound_calls": ("telephony", "agency_id"),
    "inbound_call_events": ("telephony", "agency_id"),
    "audit_events": ("audit", "agency_id"),
    "idempotency_records": ("idempotency", "agency_id"),
}


def test_every_foundation_table_has_explicit_ownership() -> None:
    assert set(TABLE_OWNERSHIP) == set(Base.metadata.tables)
    assert {
        table_name: (ownership.module, ownership.agency_column)
        for table_name, ownership in TABLE_OWNERSHIP.items()
    } == EXPECTED_OWNERSHIP


def test_agency_owned_tables_use_restrictive_foreign_keys(
    migrated_database: Engine,
) -> None:
    database_inspector = inspect(migrated_database)

    for table_name, ownership in TABLE_OWNERSHIP.items():
        if ownership.agency_column is None:
            continue

        agency_foreign_keys = [
            foreign_key
            for foreign_key in database_inspector.get_foreign_keys(table_name)
            if foreign_key["constrained_columns"] == [ownership.agency_column]
            and foreign_key["referred_table"] == "agencies"
        ]

        assert len(agency_foreign_keys) == 1
        assert agency_foreign_keys[0]["options"]["ondelete"] == "RESTRICT"


def test_foundation_relationships_match_available_parent_tables(
    migrated_database: Engine,
) -> None:
    database_inspector = inspect(migrated_database)
    expected_relationships: dict[str, set[tuple[tuple[str, ...], str]]] = {
        "google_trial_bookings": {(("session_id",), "google_trial_sessions")},
        "customer_passkeys": {(("agency_id",), "agencies"), (("agency_id", "account_id"), "customer_accounts")},
        "customer_passkey_challenges": {(("agency_id",), "agencies"), (("login_session_id",), "customer_login_sessions")},
        "ghl_trial_bookings": {(("session_id",), "ghl_trial_sessions")},
        "customer_phone_access": {
            (("agency_id", "conversation_session_id"), "conversation_sessions"),
            (("agency_id", "account_id"), "customer_accounts"),
            (("account_id", "login_session_id"), "customer_login_sessions"),
        },
        "lead_recovery_grants": {
            (("agency_id",), "agencies"),
            (("agency_id", "attempt_id"), "lead_recovery_attempts"),
            (("agency_id", "recovery_case_id"), "lead_recovery_cases"),
            (("agency_id", "appointment_id"), "hvac_appointments"),
        },
        "lead_recovery_webhooks": {(("agency_id",), "agencies"), (("agency_id", "attempt_id"), "lead_recovery_attempts")},
        "lead_recovery_cases": {
            (("agency_id",), "agencies"),
            (("agency_id", "service_request_id"), "hvac_service_requests"),
            (("agency_id", "lead_id"), "agency_leads"),
            (("agency_id", "recovered_appointment_id"), "hvac_appointments"),
            (("agency_id", "assigned_to"), "agency_memberships"),
            (("assigned_to",), "app_users"),
        },
        "lead_recovery_attempts": {(("agency_id",), "agencies"), (("agency_id", "recovery_case_id"), "lead_recovery_cases")},
        "lead_recovery_provider_events": {(("agency_id",), "agencies"), (("agency_id", "attempt_id"), "lead_recovery_attempts")},
        "lead_recovery_policies": {(("agency_id",), "agencies")},
        "lead_recovery_permissions": {(("agency_id",), "agencies")},
        "lead_recovery_ai_connections": {(("agency_id",), "agencies")},
        "ghl_calendar_bookings": {
            (("agency_id",), "agencies"),
            (("agency_id", "connection_id"), "ghl_connections"),
            (("agency_id", "appointment_id"), "hvac_appointments"),
        },
        "ghl_connections": {(("agency_id",), "agencies")},
        "ghl_deliveries": {
            (("agency_id",), "agencies"),
            (("agency_id", "connection_id"), "ghl_connections"),
            (("agency_id", "lead_id"), "agency_leads"),
        },
        "websites": {
            (("agency_id",), "agencies"),
            (("agent_binding_id", "agency_id"), "website_agent_bindings"),
            (("published_version_id", "id", "agency_id"), "website_versions"),
        },
        "website_versions": {
            (("agency_id",), "agencies"),
            (("website_id", "agency_id"), "websites"),
            (("agent_binding_id", "agency_id"), "website_agent_bindings"),
            (("created_by",), "app_users"),
        },
        "website_agent_bindings": {(("agency_id",), "agencies")},
        "outbound_phone_verifications": {(("agency_id",), "agencies")},
        "outbound_demo_calls": {(("agency_id",), "agencies")},
        "homepage_chat_visitors": {(("agency_id",), "agencies")},
        "homepage_chat_daily_usage": {(("agency_id",), "agencies")},
        "customer_mfa_factors": {
            (("agency_id",), "agencies"),
            (("account_id",), "customer_accounts"),
        },
        "customer_mfa_challenges": {
            (("agency_id",), "agencies"),
            (("account_id",), "customer_accounts"),
        },
        "customer_mfa_recovery_codes": {
            (("agency_id",), "agencies"),
            (("account_id",), "customer_accounts"),
        },
        "customer_memory_policies": {
            (("agency_id",), "agencies"),
            (("account_id",), "customer_accounts"),
        },
        "customer_memory_facts": {
            (("agency_id",), "agencies"),
            (("account_id",), "customer_accounts"),
            (("source_intake_id",), "conversation_intakes"),
        },
        "customer_memory_summaries": {
            (("agency_id",), "agencies"),
            (("account_id",), "customer_accounts"),
            (("intake_id",), "conversation_intakes"),
        },
        "customer_whatsapp_identities": {
            (("agency_id",), "agencies"),
            (("account_id",), "customer_accounts"),
        },
        "customer_memory_pairings": {
            (("agency_id",), "agencies"),
            (("binding_id",), "whatsapp_conversations"),
        },
        "whatsapp_conversations": {
            (("agency_id",), "agencies"),
            (("session_id",), "conversation_sessions"),
            (("customer_account_id",), "customer_accounts"),
        },
        "calendar_connections": {(("agency_id",), "agencies")},
        "calendar_authorizations": {
            (("agency_id",), "agencies"),
            (("actor_id",), "app_users"),
        },
        "calendar_bookings": {
            (("agency_id",), "agencies"),
            (("agency_id", "appointment_id"), "hvac_appointments"),
            (("agency_id", "connection_id"), "calendar_connections"),
        },
        "booking_notifications": {
            (("agency_id",), "agencies"),
            (("agency_id", "appointment_id"), "hvac_appointments"),
        },
        "booking_email_events": set(),
        "customer_accounts": {
            (("agency_id",), "agencies"),
            (("app_user_id",), "app_users"),
        },
        "customer_login_sessions": {(("account_id",), "customer_accounts")},
        "customer_auth_limits": set(),
        "agencies": set(),
        "app_users": set(),
        "agency_memberships": {
            (("agency_id",), "agencies"),
            (("app_user_id",), "app_users"),
        },
        "customers": {
            (("agency_id",), "agencies"),
            (("created_by",), "app_users"),
        },
        "conversation_sessions": {
            (("website_version_id", "website_id", "agency_id"), "website_versions"),
            (("website_id", "agency_id"), "websites"),
            (("website_agent_binding_id", "agency_id"), "website_agent_bindings"),
            (("agency_id",), "agencies"),
            (("initiated_by",), "app_users"),
            (("inbound_call_id",), "inbound_calls"),
        },
        "conversation_intakes": {
            (("agency_id",), "agencies"),
            (("customer_id",), "customers"),
            (("conversation_session_id",), "conversation_sessions"),
            (("created_by",), "app_users"),
        },
        "conversation_intake_confirmation_receipts": {
            (("agency_id",), "agencies"),
            (("conversation_session_id",), "conversation_sessions"),
            (("inbound_call_id",), "inbound_calls"),
        },
        "agency_receptionist_settings": {
            (("agency_id",), "agencies"),
            (("created_by",), "app_users"),
            (("updated_by",), "app_users"),
        },
        "agency_approved_faqs": {
            (("agency_id",), "agencies"),
            (("created_by",), "app_users"),
            (("updated_by",), "app_users"),
        },
        "agency_leads": {
            (("agency_id",), "agencies"),
            (("customer_id",), "customers"),
            (("conversation_intake_id",), "conversation_intakes"),
            (("created_by",), "app_users"),
            (("updated_by",), "app_users"),
        },
        "lead_handoff_requests": {
            (("agency_id",), "agencies"),
            (("lead_id",), "agency_leads"),
            (("conversation_session_id",), "conversation_sessions"),
            (("inbound_call_id",), "inbound_calls"),
            (("created_by",), "app_users"),
            (("updated_by",), "app_users"),
        },
        "agency_call_policies": {
            (("agency_id",), "agencies"),
            (("created_by",), "app_users"),
            (("updated_by",), "app_users"),
        },
        "agency_inbound_numbers": {
            (("agency_id",), "agencies"),
            (("created_by",), "app_users"),
            (("updated_by",), "app_users"),
        },
        "inbound_calls": {
            (("agency_id",), "agencies"),
            (("inbound_number_id",), "agency_inbound_numbers"),
            (("lead_id",), "agency_leads"),
        },
        "inbound_call_events": {
            (("agency_id",), "agencies"),
            (("inbound_call_id",), "inbound_calls"),
        },
        "audit_events": {
            (("agency_id",), "agencies"),
            (("actor_user_id",), "app_users"),
            (("customer_id",), "customers"),
        },
        "idempotency_records": {(("agency_id",), "agencies")},
    }

    actual_relationships = {
        table_name: {
            (tuple(foreign_key["constrained_columns"]), foreign_key["referred_table"])
            for foreign_key in database_inspector.get_foreign_keys(table_name)
        }
        for table_name in expected_relationships
    }

    assert actual_relationships == expected_relationships
