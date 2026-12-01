from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from insurance_operations.errors import ApiError, api_error_handler
from insurance_operations.ghl.provider import GhlError
from insurance_operations.ghl_trial.routes import create_ghl_trial_router
from insurance_operations.ghl_trial.service import GhlTrialService
from tests.ghl_trial_helpers import trial_settings


def app(enabled: bool = True) -> tuple[FastAPI, GhlTrialService]:
    settings = trial_settings(ghl_trial_enabled=enabled)
    service = GhlTrialService(sessionmaker(), settings)
    application = FastAPI()
    application.add_exception_handler(ApiError, api_error_handler)
    application.include_router(
        create_ghl_trial_router(settings, sessionmaker(), service)
    )
    return application, service


def headers() -> dict[str, str]:
    return {
        "X-GHL-Trial-Key": "synthetic-trial-portal-key-at-least-32-characters",
        "X-GHL-Trial-Visitor": "s" * 43,
    }


def test_trial_requires_its_own_server_key_and_visitor_identity() -> None:
    application, service = app()
    with (
        patch.object(service, "status", return_value={"state": "READY"}) as status,
        TestClient(application) as client,
    ):
        assert client.get("/api/v1/ghl-trial/status").status_code == 401
        assert (
            client.get(
                "/api/v1/ghl-trial/status",
                headers={
                    "X-Demo-Admin-Token": "synthetic-admin",
                    "X-Customer-Portal-Key": "synthetic-customer",
                },
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/api/v1/ghl-trial/status",
                headers={**headers(), "X-GHL-Trial-Visitor": "invalid"},
            ).status_code
            == 401
        )
        status.assert_not_called()
        response = client.get("/api/v1/ghl-trial/status", headers=headers())
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


def test_disabled_trial_never_reaches_the_database_or_provider() -> None:
    application, service = app(False)
    with patch.object(service, "start") as start, TestClient(application) as client:
        assert (
            client.post("/api/v1/ghl-trial/session", headers=headers()).status_code
            == 404
        )
        start.assert_not_called()


def test_provider_errors_return_sanitized_messages() -> None:
    application, service = app()
    with (
        patch.object(
            service,
            "calendars",
            side_effect=GhlError("GHL_AUTH_REQUIRED", connection_error=True),
        ),
        TestClient(application) as client,
    ):
        response = client.get("/api/v1/ghl-trial/calendars", headers=headers())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "GHL_AUTH_REQUIRED"
    assert "synthetic-trial-portal" not in response.text


def test_callback_and_calendar_selection_reject_invalid_identifiers() -> None:
    application, service = app()
    with (
        patch.object(service, "choose_location") as choose,
        TestClient(application) as client,
    ):
        assert (
            client.post(
                "/api/v1/ghl-trial/location",
                headers=headers(),
                json={"location_id": "../../foreign"},
            ).status_code
            == 422
        )
        choose.assert_not_called()
