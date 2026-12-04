from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

if TYPE_CHECKING:
    from insurance_operations.settings import ApiSettings, DatabaseSettings

SCOPES = frozenset(
    {
        "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
        "https://www.googleapis.com/auth/calendar.events.owned",
        "https://www.googleapis.com/auth/calendar.events.freebusy",
    }
)
CALLBACK_PATH = "/api/integrations/google-calendar/callback"


def validate_storage(settings: DatabaseSettings) -> None:
    if not settings.google_trial_enabled:
        return
    key = settings.google_trial_token_encryption_key
    if key is None:
        raise ValueError("GOOGLE_TRIAL_TOKEN_ENCRYPTION_KEY is required")
    try:
        Fernet(key.get_secret_value().encode())
    except (ValueError, TypeError) as error:
        raise ValueError(
            "GOOGLE_TRIAL_TOKEN_ENCRYPTION_KEY must be a Fernet key"
        ) from error


def validate_api(settings: ApiSettings) -> None:
    if not settings.google_trial_enabled:
        return
    if (
        not settings.google_trial_client_id
        or not settings.google_trial_client_id.strip()
    ):
        raise ValueError("GOOGLE_TRIAL_CLIENT_ID is required")
    if (
        settings.google_trial_client_secret is None
        or not settings.google_trial_client_secret.get_secret_value().strip()
    ):
        raise ValueError("GOOGLE_TRIAL_CLIENT_SECRET is required")
    secret = settings.google_trial_portal_secret
    if secret is None or len(secret.get_secret_value()) < 32:
        raise ValueError(
            "GOOGLE_TRIAL_PORTAL_SECRET must contain at least 32 characters"
        )
    raw = secret.get_secret_value()
    existing = (
        settings.demo_admin_token,
        settings.customer_portal_secret,
        settings.workspace_portal_secret,
        settings.workspace_bootstrap_token,
        settings.google_trial_token_encryption_key,
        settings.google_trial_client_secret,
        settings.ghl_trial_portal_secret,
        settings.calendar_token_encryption_key,
    )
    if (
        raw.strip() != raw
        or any(char in raw for char in "\r\n")
        or any(
            value is not None and value.get_secret_value() == raw for value in existing
        )
    ):
        raise ValueError(
            "GOOGLE_TRIAL_PORTAL_SECRET must be a distinct, whitespace-free access key"
        )
    origin = urlsplit(settings.web_origin)
    callback = urlsplit(settings.google_trial_redirect_uri or "")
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
            "GOOGLE_TRIAL_REDIRECT_URI must be the website origin plus "
            "/api/integrations/google-calendar/callback over HTTPS"
        )
