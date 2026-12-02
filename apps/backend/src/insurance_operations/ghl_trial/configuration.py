from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

if TYPE_CHECKING:
    from insurance_operations.settings import ApiSettings, DatabaseSettings

SCOPES = frozenset(
    {
        "contacts.readonly",
        "contacts.write",
        "calendars.readonly",
        "calendars/events.readonly",
        "calendars/events.write",
        "locations.readonly",
    }
)
INSTALL_SCOPES = SCOPES | {"oauth.readonly", "oauth.write"}
CALLBACK_PATH = "/api/integrations/calendar/callback"


def validate_storage(settings: DatabaseSettings) -> None:
    if not settings.ghl_trial_enabled:
        return
    key = settings.ghl_trial_token_encryption_key
    if key is None:
        raise ValueError("GHL_TRIAL_TOKEN_ENCRYPTION_KEY is required")
    try:
        Fernet(key.get_secret_value().encode())
    except (ValueError, TypeError) as error:
        raise ValueError(
            "GHL_TRIAL_TOKEN_ENCRYPTION_KEY must be a Fernet key"
        ) from error


def validate_api(settings: ApiSettings) -> None:
    if not settings.ghl_trial_enabled:
        return
    if not settings.ghl_trial_client_id or not settings.ghl_trial_app_id:
        raise ValueError("GHL_TRIAL_CLIENT_ID and GHL_TRIAL_APP_ID are required")
    if (
        settings.ghl_trial_client_secret is None
        or not settings.ghl_trial_client_secret.get_secret_value().strip()
    ):
        raise ValueError("GHL_TRIAL_CLIENT_SECRET is required")
    secret = settings.ghl_trial_portal_secret
    if secret is None or len(secret.get_secret_value()) < 32:
        raise ValueError("GHL_TRIAL_PORTAL_SECRET must contain at least 32 characters")
    raw = secret.get_secret_value()
    existing = (
        settings.demo_admin_token,
        settings.customer_portal_secret,
        settings.workspace_portal_secret,
        settings.workspace_bootstrap_token,
        settings.ghl_trial_token_encryption_key,
        settings.ghl_trial_client_secret,
    )
    if (
        raw.strip() != raw
        or any(char in raw for char in "\r\n")
        or any(
            value is not None and value.get_secret_value() == raw for value in existing
        )
    ):
        raise ValueError(
            "GHL_TRIAL_PORTAL_SECRET must be a distinct, whitespace-free access key"
        )
    origin = urlsplit(settings.web_origin)
    callback = urlsplit(settings.ghl_trial_redirect_uri or "")
    local = origin.hostname in {"localhost", "127.0.0.1"}
    if (
        callback.scheme not in {"http", "https"}
        or (
            callback.scheme != "https"
            and not (local and settings.app_environment.value != "production")
        )
        or (callback.scheme, callback.netloc) != (origin.scheme, origin.netloc)
        or callback.path != CALLBACK_PATH
        or callback.query
        or callback.fragment
        or callback.username
        or callback.password
    ):
        raise ValueError(
            "GHL_TRIAL_REDIRECT_URI must be the website origin plus "
            "/api/integrations/calendar/callback over HTTPS"
        )
