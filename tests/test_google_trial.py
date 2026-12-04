import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from insurance_operations.errors import ApiError
from insurance_operations.google_trial.configuration import SCOPES
from insurance_operations.google_trial.provider import (
    GoogleTrialError,
    GoogleTrialProvider,
    event_id,
    event_title,
    verify_event,
)
from insurance_operations.google_trial.schemas import BookingInput
from insurance_operations.google_trial.security import TrialVault
from tests.google_trial_helpers import trial_settings


@pytest.mark.parametrize(
    "overrides",
    [
        {"google_trial_token_encryption_key": None},
        {"google_trial_client_secret": None},
        {"google_trial_portal_secret": "short"},
        {
            "google_trial_redirect_uri": "https://foreign.example/api/integrations/google-calendar/callback"
        },
        {
            "google_trial_redirect_uri": "https://hvacline.example/api/integrations/calendar/callback"
        },
        {
            "google_trial_redirect_uri": "https://hvacline.example/api/integrations/google-calendar/callback?extra=1"
        },
    ],
)
def test_enabled_trial_rejects_incomplete_or_wrong_configuration(
    overrides: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        trial_settings(**overrides)


def test_google_trial_does_not_enable_staff_google_or_customer_identity() -> None:
    settings = trial_settings(app_environment="production")
    assert settings.google_trial_enabled
    assert not settings.google_calendar_enabled
    assert not settings.ghl_trial_enabled


def test_sealed_selections_are_bound_to_session_purpose_and_expiry() -> None:
    vault = TrialVault(Fernet.generate_key().decode())
    identifier = uuid4()
    value = vault.seal(identifier, "selection", {"calendar": "synthetic"})
    assert "synthetic" not in value
    assert (
        vault.read(identifier, "selection", value, ttl=300)["calendar"] == "synthetic"
    )
    for session, purpose in [(uuid4(), "selection"), (identifier, "credential")]:
        with pytest.raises(ApiError):
            vault.read(session, purpose, value)
    expired = vault.cipher.encrypt_at_time(
        json.dumps(
            {
                "session": str(identifier),
                "purpose": "selection",
                "values": {},
            }
        ).encode(),
        int(datetime.now(UTC).timestamp()) - 301,
    ).decode()
    with pytest.raises(ApiError):
        vault.read(identifier, "selection", expired, ttl=300)


def test_booking_requires_explicit_consent_and_rejects_extra_event_fields() -> None:
    with pytest.raises(ValidationError):
        BookingInput(request_id=uuid4(), selection="synthetic", confirmed=False)
    with pytest.raises(ValidationError):
        BookingInput.model_validate(
            {
                "request_id": str(uuid4()),
                "selection": "synthetic",
                "confirmed": True,
                "calendar_id": "foreign",
                "attendees": ["other@example.com"],
            }
        )


def test_exchange_requires_all_scopes_and_does_not_expose_refresh_token() -> None:
    def response(request: httpx.Request) -> httpx.Response:
        fields = parse_qs(request.content.decode())
        assert fields["code_verifier"] == ["synthetic-verifier"]
        return httpx.Response(
            200,
            json={
                "access_token": "synthetic-access",
                "refresh_token": "synthetic-refresh",
                "token_type": "Bearer",
                "expires_in": 3600,
                "scope": " ".join(SCOPES),
            },
        )

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        credential = GoogleTrialProvider(client).exchange(
            {"code_verifier": "synthetic-verifier"}
        )
        assert "refresh_token" not in credential.model_dump()
        assert "synthetic-access" not in repr(credential)
    with (
        httpx.Client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(
                    200,
                    json={
                        "access_token": "synthetic",
                        "expires_in": 3600,
                        "token_type": "Bearer",
                        "scope": "",
                    },
                )
            )
        ) as client,
        pytest.raises(GoogleTrialError, match="SCOPES_MISSING"),
    ):
        GoogleTrialProvider(client).exchange({})


def test_google_write_uses_stable_id_no_attendees_and_disabled_reminders() -> None:
    identifier = uuid4()
    start = datetime(2027, 1, 10, 12, tzinfo=UTC)

    def response(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.params["sendUpdates"] == "none"
        assert request.url.raw_path.startswith(
            b"/calendar/v3/calendars/test%2Fcalendar%40example.com/events?"
        )
        body = json.loads(request.content)
        assert body["id"] == event_id(identifier)
        assert body["extendedProperties"]["private"] == {
            "hvaclineTrial": str(identifier)
        }
        assert "attendees" not in body
        assert body["reminders"] == {"useDefault": False}
        return httpx.Response(200, json={"id": body["id"]})

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        GoogleTrialProvider(client, "synthetic").create(
            "test/calendar@example.com",
            identifier,
            start,
            start + timedelta(minutes=30),
            "UTC",
        )


@pytest.mark.parametrize(
    "body",
    [
        {"calendars": {"synthetic": {"errors": [{"reason": "internalError"}]}}},
        {"calendars": {}},
        {
            "calendars": {
                "synthetic": {"busy": [{"start": "invalid", "end": "invalid"}]}
            }
        },
    ],
)
def test_availability_errors_never_become_free_time(body: dict[str, object]) -> None:
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    ) as client:
        with pytest.raises(GoogleTrialError):
            GoogleTrialProvider(client, "synthetic").busy(
                "synthetic", datetime.now(UTC), datetime.now(UTC) + timedelta(days=1)
            )


def test_readback_requires_exact_reference_times_and_no_guests() -> None:
    identifier = uuid4()
    start = datetime(2027, 1, 10, 12, tzinfo=UTC)
    end = start + timedelta(minutes=30)
    value: dict[str, object] = {
        "id": event_id(identifier),
        "summary": event_title(identifier),
        "status": "confirmed",
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": end.isoformat()},
        "extendedProperties": {"private": {"hvaclineTrial": str(identifier)}},
    }
    verify_event(value, identifier, start, end)
    for changed in [
        {"id": "foreign"},
        {"status": "cancelled"},
        {"attendees": [{"email": "synthetic@example.com"}]},
        {"start": {"dateTime": end.isoformat()}},
        {"extendedProperties": {}},
    ]:
        with pytest.raises(GoogleTrialError):
            verify_event({**value, **changed}, identifier, start, end)
