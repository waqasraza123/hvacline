import secrets
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Event
from typing import cast
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from insurance_operations.database.models.google_trial import (
    GoogleTrialBooking,
    GoogleTrialDaily,
    GoogleTrialSession,
)
from insurance_operations.errors import ApiError
from insurance_operations.google_trial.configuration import SCOPES
from insurance_operations.google_trial.jobs import purge_trials
from insurance_operations.google_trial.provider import (
    Calendar,
    Credential,
    GoogleTrialError,
    GoogleTrialProvider,
    event_id,
    event_title,
)
from insurance_operations.google_trial.schemas import (
    AvailabilityInput,
    BookingInput,
    CallbackInput,
)
from insurance_operations.google_trial.security import digest
from insurance_operations.google_trial.service import GoogleTrialService
from tests.google_trial_helpers import trial_settings


class FakeProvider:
    def __init__(self) -> None:
        self.creates = 0
        self.exchanges = 0
        self.uncertain = False
        self.bad_readback = False
        self.available = True
        self.owned = True
        self.timezone = "America/New_York"
        self.saved: dict[str, object] | None = None
        self.started: Event | None = None
        self.release: Event | None = None

    def exchange(self, values: dict[str, str]) -> Credential:
        self.exchanges += 1
        assert len(values["code_verifier"]) >= 43
        return Credential(
            access_token="synthetic-access-token",
            expires_in=3600,
            token_type="Bearer",
            scope=" ".join(SCOPES),
        )

    def calendar(self, identifier: str) -> Calendar:
        if not self.owned or identifier != "synthetic-calendar@example.com":
            raise GoogleTrialError("CALENDAR_UNAVAILABLE")
        return Calendar(
            id=identifier,
            summary="Synthetic test calendar",
            timeZone=self.timezone,
            accessRole="owner",
        )

    def calendars(self) -> list[Calendar]:
        return [self.calendar("synthetic-calendar@example.com")]

    def busy(
        self, calendar: str, start: datetime, end: datetime
    ) -> list[tuple[datetime, datetime]]:
        return [] if self.available else [(start, end)]

    def create(
        self,
        calendar: str,
        identifier: UUID,
        start: datetime,
        end: datetime,
        timezone: str,
    ) -> None:
        self.creates += 1
        if self.started:
            self.started.set()
        if self.release and not self.release.wait(10):
            raise RuntimeError("Release the mocked provider")
        self.saved = {
            "id": event_id(identifier),
            "summary": event_title(identifier),
            "status": "confirmed",
            "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": end.isoformat()},
            "extendedProperties": {"private": {"hvaclineTrial": str(identifier)}},
        }
        if self.uncertain:
            raise GoogleTrialError("PROVIDER_UNAVAILABLE")

    def event(self, calendar: str, identifier: str) -> dict[str, object] | None:
        if self.saved is None:
            return None
        return {**self.saved, "id": "foreign"} if self.bad_readback else self.saved


@pytest.fixture
def trial(
    migrated_database: Engine,
) -> Iterator[tuple[GoogleTrialService, FakeProvider, str]]:
    sessions = sessionmaker(migrated_database, expire_on_commit=False)
    service = GoogleTrialService(sessions, trial_settings())
    provider = FakeProvider()

    @contextmanager
    def factory(token: str = "") -> Iterator[GoogleTrialProvider]:
        yield cast(GoogleTrialProvider, provider)

    service.factory = factory
    try:
        yield service, provider, secrets.token_urlsafe(32)
    finally:
        with sessions() as session, session.begin():
            session.execute(delete(GoogleTrialBooking))
            session.execute(delete(GoogleTrialSession))
            session.execute(delete(GoogleTrialDaily))


def connect(service: GoogleTrialService, token: str) -> None:
    service.start(token)
    url = str(service.authorize(token)["url"])
    query = parse_qs(urlsplit(url).query)
    assert query["access_type"] == ["online"]
    assert query["code_challenge_method"] == ["S256"]
    service.callback(
        token, CallbackInput(state=query["state"][0], code="synthetic-code")
    )


def booking_input(service: GoogleTrialService, token: str) -> BookingInput:
    value = service.availability(
        token,
        AvailabilityInput(
            calendar_id="synthetic-calendar@example.com",
            day=datetime.now(UTC).date() + timedelta(days=2),
        ),
    )
    return BookingInput(
        request_id=uuid4(),
        selection=cast(list[dict[str, str]], value["slots"])[0]["selection"],
        confirmed=True,
    )


def test_verified_booking_is_durable_isolated_and_never_repeats(
    trial: tuple[GoogleTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, token)
    result = service.confirm(token, data)
    assert result["state"] == "BOOKED"
    assert service.confirm(token, data) == result
    assert provider.creates == 1
    with service.sessions() as session:
        row = session.scalar(
            select(GoogleTrialSession).where(
                GoogleTrialSession.token_hash == digest(token)
            )
        )
        assert row is not None and row.credential is row.oauth_verifier is None
        assert row.token_hash != token
    with pytest.raises(ApiError):
        service.status(secrets.token_urlsafe(32))
    with pytest.raises(ApiError):
        service.confirm(token, data.model_copy(update={"request_id": uuid4()}))
    service.complete(token)
    service.complete(token)
    with service.sessions() as session:
        daily = session.get(GoogleTrialDaily, datetime.now(UTC).date())
        assert daily is not None
        assert (daily.started, daily.connected, daily.booked, daily.completed) == (
            1,
            1,
            1,
            1,
        )


@pytest.mark.parametrize("failure", ["uncertain", "bad_readback"])
def test_uncertain_write_requires_readback_without_another_post(
    trial: tuple[GoogleTrialService, FakeProvider, str], failure: str
) -> None:
    service, provider, token = trial
    connect(service, token)
    setattr(provider, failure, True)
    data = booking_input(service, token)
    first = service.confirm(token, data)
    assert cast(dict[str, object], first["booking"])["state"] == "UNKNOWN"
    assert service.confirm(token, data) == first
    provider.bad_readback = False
    assert service.reconcile(token)["state"] == "BOOKED"
    assert provider.creates == 1


def test_crash_after_intent_cannot_reissue_a_provider_write(
    trial: tuple[GoogleTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, token)
    with patch.object(
        provider, "create", side_effect=RuntimeError("simulated process interruption")
    ):
        with pytest.raises(RuntimeError):
            service.confirm(token, data)
    result = service.confirm(token, data)
    assert cast(dict[str, object], result["booking"])["state"] == "CREATING"
    assert service.reconcile(token)["state"] == "CONNECTED"
    assert provider.creates == 0


def test_parallel_confirmation_is_serialized(
    trial: tuple[GoogleTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, token)
    provider.started, provider.release = Event(), Event()
    with ThreadPoolExecutor(max_workers=1) as executor:
        result = executor.submit(service.confirm, token, data)
        assert provider.started.wait(10)
        try:
            with pytest.raises(ApiError) as busy:
                service.confirm(token, data)
            assert busy.value.code == "GOOGLE_TRIAL_BUSY"
        finally:
            provider.release.set()
        assert result.result(timeout=10)["state"] == "BOOKED"
    assert provider.creates == 1


def test_stale_busy_slot_foreign_session_and_lost_ownership_make_no_write(
    trial: tuple[GoogleTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, token)
    other = secrets.token_urlsafe(32)
    connect(service, other)
    with pytest.raises(ApiError):
        service.confirm(other, data)
    provider.available = False
    with pytest.raises(ApiError) as busy:
        service.confirm(token, data)
    assert busy.value.code == "GOOGLE_TRIAL_SLOT_UNAVAILABLE"
    provider.available, provider.owned = True, False
    with pytest.raises(GoogleTrialError):
        service.confirm(token, data)
    assert provider.creates == 0


def test_state_is_single_use_browser_bound_and_expires(
    trial: tuple[GoogleTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    service.start(token)
    state = parse_qs(urlsplit(str(service.authorize(token)["url"])).query)["state"][0]
    other = secrets.token_urlsafe(32)
    service.start(other)
    with pytest.raises(ApiError):
        service.callback(other, CallbackInput(state=state, code="synthetic"))
    assert (
        service.callback(token, CallbackInput(state=state, denied=True))["state"]
        == "READY"
    )
    with pytest.raises(ApiError):
        service.callback(token, CallbackInput(state=state, code="synthetic"))
    state = parse_qs(urlsplit(str(service.authorize(token)["url"])).query)["state"][0]
    with service.sessions() as session, session.begin():
        session.execute(
            update(GoogleTrialSession)
            .where(GoogleTrialSession.token_hash == digest(token))
            .values(oauth_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    with pytest.raises(ApiError):
        service.callback(token, CallbackInput(state=state, code="synthetic"))
    assert provider.exchanges == 0


@pytest.mark.parametrize(("day", "expected"), [("2027-03-14", 46), ("2027-11-07", 50)])
def test_dst_days_have_real_utc_slots(
    trial: tuple[GoogleTrialService, FakeProvider, str], day: str, expected: int
) -> None:
    service, _, token = trial
    connect(service, token)
    now = datetime.fromisoformat(day).replace(tzinfo=UTC) - timedelta(days=2)
    with service.sessions() as session, session.begin():
        session.execute(
            update(GoogleTrialSession).values(
                created_at=now - timedelta(minutes=1),
                expires_at=now + timedelta(minutes=30),
                credential_expires_at=now + timedelta(minutes=30),
                window_started_at=now,
            )
        )
    with patch("insurance_operations.google_trial.service.datetime") as clock:
        clock.now.return_value = now
        clock.combine.side_effect = datetime.combine
        value = service.availability(
            token,
            AvailabilityInput(calendar_id="synthetic-calendar@example.com", day=day),
        )
    assert len(cast(list[object], value["slots"])) == expected


def test_disconnect_expiry_cleanup_and_limits(
    trial: tuple[GoogleTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    service.settings.google_trial_daily_limit = 1
    connect(service, token)
    with pytest.raises(ApiError) as limit:
        service.start(secrets.token_urlsafe(32))
    assert limit.value.status_code == 429
    assert service.disconnect(token)["state"] == "DISCONNECTED"
    with pytest.raises(ApiError):
        service.calendars(token)
    now = datetime.now(UTC)
    with service.sessions() as session, session.begin():
        session.execute(
            update(GoogleTrialSession).values(
                credential="synthetic-sealed-token",
                oauth_verifier="synthetic-sealed-verifier",
                created_at=now - timedelta(days=2),
                expires_at=now - timedelta(days=1),
            )
        )
    purge_trials(service.sessions, 20)
    with service.sessions() as session:
        row = session.scalar(select(GoogleTrialSession))
        assert row is not None and row.credential is row.oauth_verifier is None
    with pytest.raises(ApiError) as expired:
        service.status(token)
    assert expired.value.status_code == 410
    assert provider.creates == 0


def test_per_session_request_limit_is_persistent(
    trial: tuple[GoogleTrialService, FakeProvider, str],
) -> None:
    service, _, token = trial
    service.start(token)
    with service.sessions() as session, session.begin():
        session.execute(update(GoogleTrialSession).values(requests=60))
    with pytest.raises(ApiError) as limited:
        service.status(token)
    assert limited.value.status_code == 429


def test_calendar_change_and_provider_expiry_close_the_demo_safely(
    trial: tuple[GoogleTrialService, FakeProvider, str],
) -> None:
    service, provider, token = trial
    connect(service, token)
    data = booking_input(service, token)
    provider.timezone = "UTC"
    with pytest.raises(ApiError) as changed:
        service.confirm(token, data)
    assert changed.value.code == "GOOGLE_TRIAL_CALENDAR_CHANGED"
    with service.sessions() as session, session.begin():
        session.execute(
            update(GoogleTrialSession).values(
                credential_expires_at=datetime.now(UTC) - timedelta(seconds=1)
            )
        )
    assert service.status(token)["state"] == "DISCONNECTED"
    with service.sessions() as session:
        assert session.scalar(select(GoogleTrialSession.credential)) is None
    assert provider.creates == 0
