from cryptography.fernet import Fernet

from insurance_operations.settings import ApiSettings


def trial_settings(**overrides: object) -> ApiSettings:
    values: dict[str, object] = {
        "app_environment": "development",
        "database_url": "postgresql://synthetic:synthetic@localhost/synthetic",
        "api_host": "127.0.0.1",
        "api_port": 8000,
        "web_origin": "https://hvacline.example",
        "ghl_trial_enabled": True,
        "ghl_trial_token_encryption_key": Fernet.generate_key().decode(),
        "ghl_trial_client_id": "synthetic-client",
        "ghl_trial_client_secret": "synthetic-oauth-secret",
        "ghl_trial_app_id": "synthetic-app",
        "ghl_trial_portal_secret": "synthetic-trial-portal-key-at-least-32-characters",
        "ghl_trial_redirect_uri": "https://hvacline.example/api/integrations/calendar/callback",
    }
    return ApiSettings(_env_file=None, **{**values, **overrides})
