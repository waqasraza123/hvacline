from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from insurance_operations.errors import ApiError, api_error_handler
from insurance_operations.google_trial.provider import GoogleTrialError
from insurance_operations.google_trial.routes import create_google_trial_router
from insurance_operations.google_trial.service import GoogleTrialService
from tests.google_trial_helpers import trial_settings


def app(enabled: bool = True) -> tuple[FastAPI, GoogleTrialService]:
    settings = trial_settings(google_trial_enabled=enabled)
    service = GoogleTrialService(sessionmaker(), settings)
    application = FastAPI()
    application.add_exception_handler(ApiError, api_error_handler)
    application.include_router(
        create_google_trial_router(settings, sessionmaker(), service)
    )
    return application, service


def headers() -> dict[str, str]:
    return {
        "X-Google-Trial-Key": "synthetic-google-trial-portal-key-at-least-32-characters",
        "X-Google-Trial-Visitor": "s" * 43,
    }


def test_trial_requires_its_own_server_key_and_visitor_identity() -> None:
    application, service = app()
    with (
        patch.object(service, "status", return_value={"state": "READY"}) as status,
        TestClient(application) as client,
    ):
        assert client.get("/api/v1/google-trial/status").status_code == 401
        assert (
            client.get(
                "/api/v1/google-trial/status",
                headers={
                    "X-Demo-Admin-Token": "synthetic-admin",
                    "X-Customer-Portal-Key": "synthetic-customer",
                },
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/api/v1/google-trial/status",
                headers={
                    "X-GHL-Trial-Key": "synthetic-ghl-key",
                    "X-GHL-Trial-Visitor": "s" * 43,
                },
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/api/v1/google-trial/status",
                headers={**headers(), "X-Google-Trial-Visitor": "invalid"},
            ).status_code
            == 401
        )
        status.assert_not_called()
        response = client.get("/api/v1/google-trial/status", headers=headers())
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


def test_disabled_trial_never_reaches_the_database_or_provider() -> None:
    application, service = app(False)
    with patch.object(service, "start") as start, TestClient(application) as client:
        assert (
            client.post("/api/v1/google-trial/session", headers=headers()).status_code
            == 404
        )
        start.assert_not_called()


def test_provider_errors_return_sanitized_messages() -> None:
    application, service = app()
    with (
        patch.object(
            service,
            "calendars",
            side_effect=GoogleTrialError("ACCESS_REQUIRED"),
        ),
        TestClient(application) as client,
    ):
        response = client.get("/api/v1/google-trial/calendars", headers=headers())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "GOOGLE_TRIAL_ACCESS_REQUIRED"
    assert "synthetic-google-trial-portal" not in response.text


def test_booking_validation_rejects_missing_consent_and_extra_destinations() -> None:
    application, service = app()
    with patch.object(service, "confirm") as confirm, TestClient(application) as client:
        response = client.post(
            "/api/v1/google-trial/booking",
            headers=headers(),
            json={
                "request_id": "00000000-0000-4000-8000-000000000001",
                "selection": "synthetic-selection",
                "confirmed": False,
                "calendar_id": "foreign",
            },
        )
        assert response.status_code == 422
        confirm.assert_not_called()
