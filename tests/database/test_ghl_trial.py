import secrets
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Event
from typing import cast
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from insurance_operations.database.models.ghl_trial import (
    GhlTrialBooking,
    GhlTrialDaily,
    GhlTrialSession,
)
from insurance_operations.errors import ApiError
from insurance_operations.ghl.provider import (
    GhlError,
    RemoteAppointment,
    RemoteCalendar,
)
from insurance_operations.ghl_trial.configuration import INSTALL_SCOPES
from insurance_operations.ghl_trial.jobs import purge_trials
from insurance_operations.ghl_trial.provider import (
    OAuthCredential,
    TrialProvider,
    trial_title,
)
from insurance_operations.ghl_trial.schemas import (
    AvailabilityInput,
    BookingInput,
    CallbackInput,
)
from insurance_operations.ghl_trial.service import GhlTrialService, digest
from tests.ghl_trial_helpers import trial_settings


class FakeProvider:
    def __init__(self) -> None:
        self.contact_creates = 0
        self.appointment_creates = 0
        self.uncertain_contact = False
        self.uncertain_appointment = False
        self.bad_readback = False
        self.foreign_calendar = False
        self.available = True
        self.company = False
        self.started: Event | None = None
        self.release: Event | None = None
        self.event: RemoteAppointment | None = None
        self.start = (datetime.now(UTC) + timedelta(days=2)).replace(
            hour=15, minute=0, second=0, microsecond=0
        )

    def exchange(self, **values: str) -> OAuthCredential:
        return OAuthCredential.model_validate(
            {
                "access_token": "synthetic-access-token",
                "expires_in": 86399,
                "scope": " ".join(INSTALL_SCOPES),
                "userType": "Company" if self.company else "Location",
                "locationId": None if self.company else "location-one",
                "companyId": "company-one",
            }
        )

    def location(self) -> tuple[str, str]:
        return "Synthetic business", "America/New_York"

    def installed_locations(self, *args: object) -> dict[str, object]:
        return {
            "locations": [{"id": "location-one", "name": "Synthetic business"}],
            "next_page": None,
        }

    def location_token(self, company_id: str, location_id: str) -> OAuthCredential:
        return self.exchange().model_copy(
            update={"userType": "Location", "locationId": location_id}
        )

    def calendar(self, identifier: str) -> RemoteCalendar:
        if identifier != "calendar-one" or self.foreign_calendar:
            raise GhlError("GHL_LOCATION_MISMATCH")
        return RemoteCalendar.model_validate(
            {
                "id": identifier,
                "locationId": "location-one",
                "name": "Synthetic calendar",
                "isActive": True,
                "calendarType": "personal",
                "slotDuration": 30,
                "slotDurationUnit": "mins",
            }
        )

    def calendars(self) -> list[RemoteCalendar]:
        return [self.calendar("calendar-one")]

    def free_slots(self, *args: object) -> set[datetime]:
        return {self.start} if self.available else set()

    def match_contact(self, *args: object) -> str | None:
        return None

    def create_contact(self, values: dict[str, object]) -> str:
        self.contact_creates += 1
        if self.uncertain_contact:
            raise GhlError("GHL_NETWORK_UNAVAILABLE", ambiguous=True)
        return "contact-one"

    def create_test_appointment(
        self,
        identifier: UUID,
        calendar_id: str,
        contact_id: str,
        starts_at: datetime,
        ends_at: datetime,
    ) -> str:
        self.appointment_creates += 1
        if self.started is not None:
            self.started.set()
        if self.release is not None and not self.release.wait(10):
            raise RuntimeError("Release the mocked provider")
        self.event = RemoteAppointment.model_validate(
            {
                "id": "event-one",
                "locationId": "location-one",
                "calendarId": calendar_id,
                "contactId": contact_id,
                "title": trial_title(identifier),
                "appointmentStatus": "confirmed",
                "startTime": starts_at,
                "endTime": ends_at,
            }
        )
        if self.uncertain_appointment:
            raise GhlError("GHL_NETWORK_UNAVAILABLE", ambiguous=True)
        return "event-one"

    def appointment(self, identifier: str) -> RemoteAppointment:
        assert self.event is not None
        if self.bad_readback:
            return self.event.model_copy(update={"locationId": "foreign"})
        return self.event

    def find_test_appointment(self, *args: object) -> str | None:
        return self.event.id if self.event else None


@pytest.fixture
def trial(
    migrated_database: Engine,
) -> Iterator[tuple[GhlTrialService, FakeProvider, str]]:
    sessions = sessionmaker(migrated_database, expire_on_commit=False)
    service = GhlTrialService(sessions, trial_settings())
    provider = FakeProvider()

    @contextmanager
    def factory(token: str, location: str) -> Iterator[TrialProvider]:
        yield cast(TrialProvider, provider)

    service.factory = factory
    token = secrets.token_urlsafe(32)
    try:
        yield service, provider, token
    finally:
        with sessions() as session, session.begin():
            session.execute(delete(GhlTrialBooking))
            session.execute(delete(GhlTrialSession))
            session.execute(delete(GhlTrialDaily))


def connect(service: GhlTrialService, token: str) -> None:
    service.start(token)
    url = str(service.authorize(token)["url"])
    state = parse_qs(urlsplit(url).query)["state"][0]
    service.callback(token, CallbackInput(state=state, code="synthetic-code"))


def booking_input(
    service: GhlTrialService, provider: FakeProvider, token: str
) -> BookingInput:
    response = service.availability(
        token, AvailabilityInput(calendar_id="calendar-one", day=provider.start.date())
    )
    slots = cast(list[dict[str, str]], response["slots"])
    return BookingInput(
        request_id=uuid4(),
        selection=slots[0]["selection"],
        name="Synthetic visitor",
        email="visitor@example.com",
        confirmed=True,
    )


def test_verified_booking_is_private_durable_and_idempotent(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, provider, token)
    response = service.confirm(token, data)
    assert response["state"] == "BOOKED"
    assert cast(dict[str, object], response["booking"])["state"] == "CONFIRMED"
    assert service.confirm(token, data) == response
    assert provider.contact_creates == provider.appointment_creates == 1
    with service.sessions() as session:
        row = session.scalar(
            select(GhlTrialSession).where(GhlTrialSession.token_hash == digest(token))
        )
        assert row is not None and row.credential is None
        assert row.token_hash != token
    with pytest.raises(ApiError):
        service.status(secrets.token_urlsafe(32))
    assert "visitor@example.com" not in str(response)
    service.complete(token)
    service.complete(token)
    with service.sessions() as session:
        daily = session.get(GhlTrialDaily, datetime.now(UTC).date())
        assert daily is not None
        assert (daily.started, daily.connected, daily.booked, daily.completed) == (
            1,
            1,
            1,
            1,
        )


def test_lost_appointment_response_reconciles_by_read_without_creating_again(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, provider, token)
    provider.uncertain_appointment = True
    first = service.confirm(token, data)
    assert cast(dict[str, object], first["booking"])["state"] == "UNKNOWN"
    assert service.confirm(token, data) == first
    assert service.reconcile(token)["state"] == "BOOKED"
    assert provider.appointment_creates == 1


def test_unknown_contact_and_wrong_readback_never_produce_success_or_resend(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, provider, token)
    provider.uncertain_contact = True
    first = service.confirm(token, data)
    assert cast(dict[str, object], first["booking"])["state"] == "CONTACT_UNKNOWN"
    service.confirm(token, data)
    service.reconcile(token)
    assert provider.contact_creates == 1
    assert provider.appointment_creates == 0


def test_wrong_readback_retains_credentials_for_read_only_recovery(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    provider.bad_readback = True
    result = service.confirm(token, booking_input(service, provider, token))
    assert cast(dict[str, object], result["booking"])["state"] == "UNKNOWN"
    provider.bad_readback = False
    assert service.reconcile(token)["state"] == "BOOKED"
    assert provider.appointment_creates == 1


def test_changed_request_and_parallel_confirmation_cannot_duplicate_booking(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, provider, token)
    provider.started, provider.release = Event(), Event()
    with ThreadPoolExecutor(max_workers=1) as executor:
        result = executor.submit(service.confirm, token, data)
        assert provider.started.wait(10)
        try:
            with pytest.raises(ApiError) as busy:
                service.confirm(token, data)
            assert busy.value.code == "GHL_TRIAL_BUSY"
        finally:
            provider.release.set()
        assert result.result(timeout=10)["state"] == "BOOKED"
    with pytest.raises(ApiError):
        service.confirm(token, data.model_copy(update={"name": "Changed visitor"}))
    assert provider.appointment_creates == 1


def test_stale_slot_and_foreign_calendar_make_no_writes(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, provider, token)
    provider.available = False
    with pytest.raises(ApiError, match="no longer available"):
        service.confirm(token, data)
    provider.foreign_calendar = True
    with pytest.raises(GhlError):
        service.confirm(token, data)
    assert provider.contact_creates == provider.appointment_creates == 0


def test_oauth_state_is_single_use_browser_bound_and_denial_creates_no_records(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    service.start(token)
    url = str(service.authorize(token)["url"])
    state = parse_qs(urlsplit(url).query)["state"][0]
    other = secrets.token_urlsafe(32)
    service.start(other)
    with pytest.raises(ApiError):
        service.callback(other, CallbackInput(state=state, code="synthetic-code"))
    assert (
        service.callback(token, CallbackInput(state=state, denied=True))["state"]
        == "READY"
    )
    with pytest.raises(ApiError):
        service.callback(token, CallbackInput(state=state, code="synthetic-code"))
    assert provider.contact_creates == provider.appointment_creates == 0


def test_company_install_selects_only_an_accessible_installed_location(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    provider.company = True
    connect(service, token)
    assert service.status(token)["state"] == "CHOOSE_LOCATION"
    with pytest.raises(ApiError) as forbidden:
        service.choose_location(token, "foreign")
    assert forbidden.value.status_code == 403
    assert service.choose_location(token, "location-one")["state"] == "CONNECTED"


def test_disconnect_expiry_and_cleanup_remove_credentials(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, _, token = trial
    connect(service, token)
    assert service.disconnect(token)["state"] == "DISCONNECTED"
    with pytest.raises(ApiError):
        service.calendars(token)
    now = datetime.now(UTC)
    with service.sessions() as session, session.begin():
        session.execute(
            update(GhlTrialSession).values(
                credential="synthetic-encrypted-value",
                created_at=now - timedelta(days=2),
                expires_at=now - timedelta(days=1),
            )
        )
    purge_trials(service.sessions, 20)
    with service.sessions() as session:
        assert session.scalar(select(GhlTrialSession.credential)) is None
    with pytest.raises(ApiError) as expired:
        service.status(token)
    assert expired.value.status_code == 410


def test_expired_oauth_state_cannot_be_exchanged(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, _, token = trial
    service.start(token)
    url = str(service.authorize(token)["url"])
    state = parse_qs(urlsplit(url).query)["state"][0]
    with service.sessions() as session, session.begin():
        session.execute(
            update(GhlTrialSession).values(
                oauth_expires_at=datetime.now(UTC) - timedelta(seconds=1)
            )
        )
    with pytest.raises(ApiError) as expired:
        service.callback(token, CallbackInput(state=state, code="synthetic-code"))
    assert expired.value.code == "GHL_TRIAL_OAUTH_STATE_INVALID"


def test_daily_limit_and_per_session_budget_are_persistent(
    trial: tuple[GhlTrialService, FakeProvider, str],
) -> None:
    service, _, token = trial
    service.settings.ghl_trial_daily_limit = 1
    service.start(token)
    with pytest.raises(ApiError) as daily:
        service.start(secrets.token_urlsafe(32))
    assert daily.value.status_code == 429
    with service.sessions() as session, session.begin():
        session.execute(update(GhlTrialSession).values(requests=60))
    with pytest.raises(ApiError) as budget:
        service.status(token)
    assert budget.value.status_code == 429
