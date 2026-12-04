import base64
import hashlib
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, time, timedelta
from typing import Literal
from urllib.parse import urlencode
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from insurance_operations.database.models.google_trial import (
    GoogleTrialBooking,
    GoogleTrialDaily,
    GoogleTrialSession,
)
from insurance_operations.google_trial.configuration import SCOPES
from insurance_operations.google_trial.provider import (
    GoogleTrialError,
    event_id,
    instant,
    open_google_provider,
    verify_event,
)
from insurance_operations.google_trial.schemas import (
    AvailabilityInput,
    BookingInput,
    CallbackInput,
)
from insurance_operations.google_trial.security import TrialVault, digest, failure
from insurance_operations.job_execution import job_budget
from insurance_operations.settings import ApiSettings

SESSION_SECONDS = 1800
DEMO_MINUTES = 30


class GoogleTrialService:
    def __init__(self, sessions: sessionmaker[Session], settings: ApiSettings) -> None:
        self.sessions = sessions
        self.settings = settings
        self.factory = open_google_provider

    @property
    def vault(self) -> TrialVault:
        key = self.settings.google_trial_token_encryption_key
        if key is None:
            raise failure("DISABLED", "This demo is not available yet.", 404)
        return TrialVault(key.get_secret_value())

    @contextmanager
    def guard(self, token: str) -> Iterator[None]:
        with self.sessions() as session, session.begin():
            if not session.scalar(
                text("SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 0))"),
                {"key": "hvacline.google-trial:" + digest(token)},
            ):
                raise failure(
                    "BUSY",
                    "An operation is in progress. Check status before trying again.",
                )
            with job_budget(25):
                yield

    def load(self, token: str) -> GoogleTrialSession:
        expired = False
        with self.sessions() as session, session.begin():
            row = session.scalar(
                select(GoogleTrialSession).where(
                    GoogleTrialSession.token_hash == digest(token)
                )
            )
            if row is None:
                raise failure(
                    "SESSION_REQUIRED",
                    "Open the demo again to start a private session.",
                    401,
                )
            now = datetime.now(UTC)
            if row.expires_at <= now:
                row.credential = row.oauth_state_hash = row.oauth_verifier = None
                row.state = "DISCONNECTED"
                expired = True
            else:
                if (
                    row.state == "CONNECTED"
                    and row.credential_expires_at is not None
                    and row.credential_expires_at <= now
                ):
                    row.credential = None
                    row.state = "DISCONNECTED"
                if row.window_started_at <= now - timedelta(minutes=1):
                    row.window_started_at, row.requests = now, 0
                if row.requests >= 60:
                    raise failure(
                        "RATE_LIMITED",
                        "Please wait a minute before trying again.",
                        429,
                    )
                row.requests += 1
            session.flush()
            session.expunge(row)
        if expired:
            raise failure(
                "EXPIRED",
                "Your private demo session has expired. Its connection is closed.",
                410,
            )
        return row

    def change(self, row: GoogleTrialSession, **values: object) -> None:
        with self.sessions() as session, session.begin():
            session.execute(
                update(GoogleTrialSession)
                .where(GoogleTrialSession.id == row.id)
                .values(**values)
            )
        for key, value in values.items():
            setattr(row, key, value)

    def booking(self, row: GoogleTrialSession) -> GoogleTrialBooking | None:
        with self.sessions() as session:
            result = session.scalar(
                select(GoogleTrialBooking).where(
                    GoogleTrialBooking.session_id == row.id
                )
            )
            if result is not None:
                session.expunge(result)
            return result

    def change_booking(self, row: GoogleTrialBooking, **values: object) -> None:
        with self.sessions() as session, session.begin():
            session.execute(
                update(GoogleTrialBooking)
                .where(GoogleTrialBooking.id == row.id)
                .values(**values)
            )
        for key, value in values.items():
            setattr(row, key, value)

    def count(self, column: Literal["connected", "completed"]) -> None:
        today = datetime.now(UTC).date()
        with self.sessions() as session, session.begin():
            session.execute(
                insert(GoogleTrialDaily).values(day=today).on_conflict_do_nothing()
            )
            field = getattr(GoogleTrialDaily, column)
            session.execute(
                update(GoogleTrialDaily)
                .where(GoogleTrialDaily.day == today)
                .values({column: field + 1})
            )

    def view(self, row: GoogleTrialSession) -> dict[str, object]:
        booking = self.booking(row)
        receipt: dict[str, object] | None = None
        if booking is not None:
            receipt = {
                "reference": str(booking.id),
                "state": booking.state,
                "calendar_name": booking.calendar_name,
                "starts_at": booking.starts_at.isoformat(),
                "ends_at": booking.ends_at.isoformat(),
                "timezone": booking.timezone,
                "error_code": booking.error_code,
            }
        return {
            "state": row.state,
            "expires_at": row.expires_at.isoformat(),
            "booking": receipt,
        }

    def start(self, token: str) -> dict[str, object]:
        with self.guard(token):
            with self.sessions() as session, session.begin():
                existing = session.scalar(
                    select(GoogleTrialSession.id).where(
                        GoogleTrialSession.token_hash == digest(token)
                    )
                )
                if existing is None:
                    now = datetime.now(UTC)
                    session.execute(
                        insert(GoogleTrialDaily)
                        .values(day=now.date())
                        .on_conflict_do_nothing()
                    )
                    daily = session.get(
                        GoogleTrialDaily, now.date(), with_for_update=True
                    )
                    if (
                        daily is None
                        or daily.started >= self.settings.google_trial_daily_limit
                    ):
                        raise failure(
                            "DAILY_LIMIT",
                            "The demo has reached its daily limit. Please try again tomorrow.",
                            429,
                        )
                    daily.started += 1
                    session.add(
                        GoogleTrialSession(
                            id=uuid4(),
                            token_hash=digest(token),
                            state="READY",
                            created_at=now,
                            expires_at=now + timedelta(seconds=SESSION_SECONDS),
                            window_started_at=now,
                            requests=0,
                        )
                    )
            return self.view(self.load(token))

    def status(self, token: str) -> dict[str, object]:
        with self.guard(token):
            return self.view(self.load(token))

    def authorize(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            if row.state not in {"READY", "AUTHORIZING"} or self.booking(row):
                raise failure(
                    "ALREADY_CONNECTED", "Continue the current demo or disconnect it."
                )
            state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
            challenge = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .rstrip(b"=")
                .decode()
            )
            self.change(
                row,
                state="AUTHORIZING",
                oauth_state_hash=digest(state),
                oauth_expires_at=datetime.now(UTC) + timedelta(minutes=10),
                oauth_verifier=self.vault.seal(row.id, "verifier", {"value": verifier}),
            )
            return {
                "url": "https://accounts.google.com/o/oauth2/v2/auth?"
                + urlencode(
                    {
                        "client_id": self.settings.google_trial_client_id,
                        "redirect_uri": self.settings.google_trial_redirect_uri,
                        "response_type": "code",
                        "scope": " ".join(sorted(SCOPES)),
                        "state": state,
                        "access_type": "online",
                        "prompt": "select_account consent",
                        "code_challenge": challenge,
                        "code_challenge_method": "S256",
                        "include_granted_scopes": "false",
                    }
                )
            }

    def callback(self, token: str, data: CallbackInput) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            now = datetime.now(UTC)
            if (
                row.state != "AUTHORIZING"
                or row.oauth_state_hash is None
                or not secrets.compare_digest(row.oauth_state_hash, digest(data.state))
                or row.oauth_expires_at is None
                or row.oauth_expires_at <= now
                or not row.oauth_verifier
            ):
                raise failure(
                    "STATE_INVALID", "Start approval again from the demo.", 400
                )
            sealed = row.oauth_verifier
            self.change(
                row,
                state="READY",
                oauth_state_hash=None,
                oauth_verifier=None,
                oauth_expires_at=None,
            )
            if data.denied:
                return self.view(row)
            if data.code is None:
                raise failure("CODE_REQUIRED", "Google approval did not complete.", 400)
            verifier = str(
                self.vault.read(row.id, "verifier", sealed, ttl=600)["value"]
            )
            secret = self.settings.google_trial_client_secret
            if secret is None:
                raise failure("DISABLED", "This demo is not available yet.", 404)
            with self.factory() as provider:
                credential = provider.exchange(
                    {
                        "grant_type": "authorization_code",
                        "code": data.code.get_secret_value(),
                        "client_id": self.settings.google_trial_client_id or "",
                        "client_secret": secret.get_secret_value(),
                        "redirect_uri": self.settings.google_trial_redirect_uri or "",
                        "code_verifier": verifier,
                    }
                )
            self.change(
                row,
                state="CONNECTED",
                connected_at=now,
                credential=self.vault.seal(
                    row.id,
                    "credential",
                    {
                        "token": credential.access_token.get_secret_value(),
                    },
                ),
                credential_expires_at=min(
                    row.expires_at, now + timedelta(seconds=credential.expires_in)
                ),
            )
            self.count("connected")
            return self.view(row)

    def access(self, row: GoogleTrialSession) -> str:
        if (
            row.state != "CONNECTED"
            or not row.credential
            or row.credential_expires_at is None
            or row.credential_expires_at <= datetime.now(UTC)
        ):
            raise failure(
                "ACCESS_EXPIRED",
                "Your temporary connection has closed. Check your calendar directly.",
            )
        return str(self.vault.read(row.id, "credential", row.credential)["token"])

    def calendars(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            with self.factory(self.access(row)) as provider:
                calendars = provider.calendars()
            return {
                "calendars": [
                    {"id": item.id, "name": item.summary, "timezone": item.timeZone}
                    for item in calendars
                ]
            }

    def availability(self, token: str, data: AvailabilityInput) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            if self.booking(row):
                raise failure("ALREADY_SUBMITTED", "Check the existing booking status.")
            with self.factory(self.access(row)) as provider:
                calendar = provider.calendar(data.calendar_id)
                zone = ZoneInfo(calendar.timeZone)
                now = datetime.now(UTC)
                today = now.astimezone(zone).date()
                if not today <= data.day <= today + timedelta(days=60):
                    raise failure(
                        "DATE_INVALID", "Choose a date within the next 60 days.", 422
                    )
                start = datetime.combine(data.day, time.min, zone).astimezone(UTC)
                end = datetime.combine(
                    data.day + timedelta(days=1), time.min, zone
                ).astimezone(UTC)
                busy = provider.busy(calendar.id, start, end)
            slots = []
            cursor = start
            while cursor + timedelta(minutes=DEMO_MINUTES) <= end:
                until = cursor + timedelta(minutes=DEMO_MINUTES)
                if cursor > now + timedelta(minutes=5) and not any(
                    cursor < stop and until > begin for begin, stop in busy
                ):
                    slots.append(
                        {
                            "starts_at": cursor.isoformat(),
                            "ends_at": until.isoformat(),
                            "selection": self.vault.seal(
                                row.id,
                                "selection",
                                {
                                    "calendar": calendar.id,
                                    "name": calendar.summary,
                                    "timezone": calendar.timeZone,
                                    "start": cursor.isoformat(),
                                    "end": until.isoformat(),
                                },
                            ),
                        }
                    )
                cursor = until
            return {
                "timezone": calendar.timeZone,
                "calendar_name": calendar.summary,
                "minutes": DEMO_MINUTES,
                "slots": slots,
            }

    def confirm(self, token: str, data: BookingInput) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            fingerprint = self.vault.fingerprint(data)
            existing = self.booking(row)
            if existing:
                if existing.request_id != data.request_id or not secrets.compare_digest(
                    existing.fingerprint, fingerprint
                ):
                    raise failure(
                        "ALREADY_SUBMITTED",
                        "This demo already has a booking request. Check status.",
                    )
                return self.view(row)
            values = self.vault.read(row.id, "selection", data.selection, ttl=300)
            try:
                calendar_id = str(values["calendar"])
                starts, ends = instant(values["start"]), instant(values["end"])
                if ends - starts != timedelta(
                    minutes=DEMO_MINUTES
                ) or starts <= datetime.now(UTC):
                    raise ValueError
            except (KeyError, ValueError):
                raise failure(
                    "SELECTION_EXPIRED", "Refresh available times and choose again."
                ) from None
            with self.factory(self.access(row)) as provider:
                calendar = provider.calendar(calendar_id)
                if (
                    calendar.timeZone != values["timezone"]
                    or calendar.summary != values["name"]
                ):
                    raise failure(
                        "CALENDAR_CHANGED",
                        "Your calendar changed. Refresh available times.",
                    )
                if provider.busy(calendar.id, starts, ends):
                    raise failure(
                        "SLOT_UNAVAILABLE",
                        "That time is now busy. Refresh available times.",
                    )
                identifier = uuid4()
                booking = GoogleTrialBooking(
                    id=identifier,
                    session_id=row.id,
                    request_id=data.request_id,
                    fingerprint=fingerprint,
                    state="CREATING",
                    calendar_id=calendar.id,
                    calendar_name=calendar.summary,
                    timezone=calendar.timeZone,
                    starts_at=starts,
                    ends_at=ends,
                    event_id=event_id(identifier),
                    created_at=datetime.now(UTC),
                )
                with self.sessions() as session, session.begin():
                    session.add(booking)
                    session.flush()
                    session.expunge(booking)
                try:
                    provider.create(
                        calendar.id, identifier, starts, ends, calendar.timeZone
                    )
                    result = provider.event(calendar.id, booking.event_id)
                    if result is None:
                        raise GoogleTrialError("READBACK_PENDING")
                    verify_event(result, identifier, starts, ends)
                except GoogleTrialError as error:
                    self.change_booking(booking, state="UNKNOWN", error_code=error.code)
                    return self.view(row)
            return self.finish(row, booking)

    def finish(
        self, row: GoogleTrialSession, booking: GoogleTrialBooking
    ) -> dict[str, object]:
        now = datetime.now(UTC)
        with self.sessions() as session, session.begin():
            session.execute(
                update(GoogleTrialBooking)
                .where(GoogleTrialBooking.id == booking.id)
                .values(state="CONFIRMED", error_code=None)
            )
            session.execute(
                update(GoogleTrialSession)
                .where(GoogleTrialSession.id == row.id)
                .values(
                    state="BOOKED",
                    credential=None,
                    credential_expires_at=None,
                    oauth_state_hash=None,
                    oauth_verifier=None,
                    oauth_expires_at=None,
                )
            )
            session.execute(
                insert(GoogleTrialDaily).values(day=now.date()).on_conflict_do_nothing()
            )
            session.execute(
                update(GoogleTrialDaily)
                .where(GoogleTrialDaily.day == now.date())
                .values(booked=GoogleTrialDaily.booked + 1)
            )
        row.state, row.credential = "BOOKED", None
        return self.view(row)

    def reconcile(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            booking = self.booking(row)
            if booking is None or booking.state == "CONFIRMED":
                return self.view(row)
            with self.factory(self.access(row)) as provider:
                result = provider.event(booking.calendar_id, booking.event_id)
                if result is None:
                    self.change_booking(
                        booking, state="UNKNOWN", error_code="READBACK_PENDING"
                    )
                    return self.view(row)
                verify_event(result, booking.id, booking.starts_at, booking.ends_at)
            return self.finish(row, booking)

    def disconnect(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            self.change(
                row,
                state="DISCONNECTED",
                credential=None,
                credential_expires_at=None,
                oauth_state_hash=None,
                oauth_verifier=None,
                oauth_expires_at=None,
            )
            return self.view(row)

    def complete(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            booking = self.booking(row)
            if booking and booking.state == "CONFIRMED" and row.completed_at is None:
                self.change(row, completed_at=datetime.now(UTC))
                self.count("completed")
            return self.view(row)
