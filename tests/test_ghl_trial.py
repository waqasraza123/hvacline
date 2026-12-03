import json
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy.orm import sessionmaker

from insurance_operations.database.models.ghl_trial import GhlTrialSession
from insurance_operations.errors import ApiError
from insurance_operations.ghl.provider import (
    GhlError,
    RemoteAppointment,
    RemoteCalendar,
)
from insurance_operations.ghl_trial.configuration import SCOPES
from insurance_operations.ghl_trial.provider import (
    TrialProvider,
    calendar_minutes,
    trial_title,
    verify_appointment,
)
from insurance_operations.ghl_trial.schemas import BookingInput, CallbackInput
from insurance_operations.ghl_trial.service import GhlTrialService, TrialVault, digest
from tests.ghl_trial_helpers import trial_settings


def test_approval_keeps_login_in_the_installation_window() -> None:
    settings = trial_settings()
    service = GhlTrialService(sessionmaker(), settings)
    row = GhlTrialSession(state="READY")
    with (
        patch.object(service, "guard", return_value=nullcontext()),
        patch.object(service, "load", return_value=row),
        patch.object(service, "booking", return_value=None),
        patch.object(service, "change") as change,
    ):
        url = urlsplit(str(service.authorize("s" * 43)["url"]))
    query = parse_qs(url.query)
    assert url.scheme == "https"
    assert url.netloc == "marketplace.gohighlevel.com"
    assert url.path == "/v2/oauth/chooselocation"
    assert query["loginWindowOpenMode"] == ["self"]
    assert query["response_type"] == ["code"]
    assert query["client_id"] == [settings.ghl_trial_client_id]
    assert query["redirect_uri"] == [settings.ghl_trial_redirect_uri]
    state = query["state"][0]
    assert len(state) == 43
    assert change.call_args.kwargs["oauth_state_hash"] == digest(state)
    assert change.call_args.kwargs["state"] == "AUTHORIZING"


def test_trial_is_independent_of_development_identity_and_requires_configuration() -> (
    None
):
    settings = trial_settings(app_environment="production", ghl_enabled=False)
    assert settings.ghl_trial_enabled
    assert not settings.demo_sandbox_enabled
    with pytest.raises(ValidationError, match="ENCRYPTION_KEY"):
        trial_settings(ghl_trial_token_encryption_key=None)
    with pytest.raises(ValidationError, match="PORTAL_SECRET"):
        trial_settings(ghl_trial_portal_secret="short")
    with pytest.raises(ValidationError, match="distinct"):
        trial_settings(
            customer_portal_secret="synthetic-trial-portal-key-at-least-32-characters"
        )
    with pytest.raises(ValidationError, match="REDIRECT_URI"):
        trial_settings(
            ghl_trial_redirect_uri="https://foreign.example/api/integrations/calendar/callback"
        )
    assert not trial_settings(
        ghl_trial_enabled=False, ghl_trial_client_id=None
    ).ghl_trial_enabled


def test_ciphertexts_are_bound_to_session_purpose_and_expiry() -> None:
    vault = TrialVault(Fernet.generate_key().decode())
    identifier = uuid4()
    value = vault.seal(identifier, "selection", {"calendar": "synthetic-calendar"})
    assert (
        vault.read(identifier, "selection", value)["calendar"] == "synthetic-calendar"
    )
    for session, purpose in ((uuid4(), "selection"), (identifier, "credential")):
        with pytest.raises(ApiError):
            vault.read(session, purpose, value)
    old = vault.cipher.encrypt_at_time(
        json.dumps(
            {"session": str(identifier), "purpose": "selection", "values": {}}
        ).encode(),
        int(datetime.now(UTC).timestamp()) - 301,
    ).decode()
    with pytest.raises(ApiError):
        vault.read(identifier, "selection", old, ttl=300)


def test_confirmation_requires_consent_and_valid_contact_details() -> None:
    values = {
        "request_id": str(uuid4()),
        "selection": "synthetic-selection",
        "name": "Synthetic Visitor",
        "email": "visitor@example.com",
        "confirmed": True,
    }
    assert BookingInput.model_validate(values).name == "Synthetic Visitor"
    for changes in (
        {"confirmed": False},
        {"email": "invalid"},
        {"name": "invalid\nname"},
        {"location_id": "foreign"},
    ):
        with pytest.raises(ValidationError):
            BookingInput.model_validate({**values, **changes})
    with pytest.raises(ValidationError):
        CallbackInput(state="wrong")


def test_oauth_exchange_uses_form_encoding_and_does_not_retain_refresh_tokens() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/oauth/token"
        assert request.headers["Content-Type"].startswith(
            "application/x-www-form-urlencoded"
        )
        body = parse_qs(request.content.decode())
        assert body["code"] == ["synthetic-code"]
        assert body["grant_type"] == ["authorization_code"]
        return httpx.Response(
            200,
            json={
                "access_token": "synthetic-access-token",
                "refresh_token": "must-not-retain",
                "expires_in": 86399,
                "scope": " ".join(SCOPES),
                "userType": "Location",
                "locationId": "location-one",
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        credential = TrialProvider(client, "", "").exchange(
            code="synthetic-code",
            client_id="synthetic-client",
            client_secret="synthetic-secret",
            redirect_uri="https://hvacline.example/api/integrations/calendar/callback",
        )
    assert "refresh_token" not in credential.model_dump()
    assert "synthetic-access-token" not in repr(credential)


def test_trial_appointment_keeps_provider_validation_and_suppresses_notifications() -> (
    None
):
    identifier = uuid4()
    start = datetime.now(UTC) + timedelta(days=1)
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        data = json.loads(request.content)
        assert data["toNotify"] is False
        assert data["ignoreDateRange"] is False
        assert data["ignoreFreeSlotValidation"] is False
        assert data["title"] == trial_title(identifier)
        assert data["locationId"] == "location-one"
        return httpx.Response(200, json={"id": "event-one"})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert (
            TrialProvider(
                client, "synthetic-token", "location-one"
            ).create_test_appointment(
                identifier,
                "calendar-one",
                "contact-one",
                start,
                start + timedelta(minutes=30),
            )
            == "event-one"
        )
    assert len(requests) == 1


@pytest.mark.parametrize(
    "mutation",
    [
        {"locationId": "foreign"},
        {"calendarId": "foreign"},
        {"contactId": "foreign"},
        {"appointmentStatus": "new"},
        {"isRecurring": True},
        {"deleted": True},
    ],
)
def test_readback_requires_exact_destination_and_confirmed_result(
    mutation: dict[str, object],
) -> None:
    identifier = uuid4()
    start = datetime.now(UTC) + timedelta(days=1)
    end = start + timedelta(minutes=30)
    appointment = RemoteAppointment.model_validate(
        {
            "id": "event-one",
            "locationId": "location-one",
            "calendarId": "calendar-one",
            "contactId": "contact-one",
            "title": trial_title(identifier),
            "appointmentStatus": "confirmed",
            "startTime": start,
            "endTime": end,
            **mutation,
        }
    )
    with pytest.raises(GhlError, match="READBACK_MISMATCH"):
        verify_appointment(
            appointment,
            location_id="location-one",
            calendar_id="calendar-one",
            contact_id="contact-one",
            identifier=identifier,
            starts_at=start,
            ends_at=end,
        )


def test_calendar_discovery_excludes_unsupported_types_and_foreign_accounts() -> None:
    rows = [
        {
            "id": "calendar-one",
            "locationId": "location-one",
            "name": "Synthetic calendar",
            "isActive": True,
            "calendarType": "personal",
            "slotDuration": 30,
            "slotDurationUnit": "mins",
        }
    ]

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"calendars": rows})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        provider = TrialProvider(client, "synthetic-token", "location-one")
        assert calendar_minutes(provider.calendars()[0]) == 30
        rows[0]["calendarType"] = "class"
        assert provider.calendars() == []
        rows[0]["locationId"] = "foreign"
        with pytest.raises(GhlError, match="LOCATION_MISMATCH"):
            provider.calendars()


def test_supported_calendar_rejects_variable_duration() -> None:
    calendar = RemoteCalendar.model_validate(
        {
            "id": "calendar-one",
            "locationId": "location-one",
            "name": "Synthetic calendar",
            "isActive": True,
            "calendarType": "personal",
            "slotDuration": 30,
            "slotDurationUnit": "mins",
            "durationOptions": [{"duration": 60}],
        }
    )
    with pytest.raises(GhlError):
        calendar_minutes(calendar)


def test_agency_discovery_restricts_locations_to_installer_and_installed_app() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.params["restrictToUserLocations"] == "true"
        assert request.url.params["isInstalled"] == "true"
        assert request.url.params["appId"] == "synthetic-app"
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "_id": "location-one",
                        "name": "Synthetic location",
                        "isInstalled": True,
                    }
                ],
                "pagination": {"hasNextPage": False},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        page = TrialProvider(client, "synthetic-company-token", "").installed_locations(
            "company-one", "synthetic-app"
        )
    assert page == {
        "locations": [{"id": "location-one", "name": "Synthetic location"}],
        "next_page": None,
    }
