import hashlib
import hmac
import json
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from insurance_operations.database.models.ghl_trial import (
    GhlTrialBooking,
    GhlTrialDaily,
    GhlTrialSession,
)
from insurance_operations.errors import ApiError
from insurance_operations.ghl.provider import GhlError
from insurance_operations.ghl_trial.configuration import INSTALL_SCOPES, SCOPES
from insurance_operations.ghl_trial.provider import (
    OAuthCredential,
    TrialProvider,
    calendar_minutes,
    open_trial_provider,
    verify_appointment,
)
from insurance_operations.ghl_trial.schemas import (
    AvailabilityInput,
    BookingInput,
    CallbackInput,
)
from insurance_operations.job_execution import JobDeadlineExceeded, job_budget
from insurance_operations.settings import ApiSettings

SESSION_SECONDS = 1800


def failure(code: str, message: str, status: int = 409) -> ApiError:
    return ApiError(
        status_code=status,
        code=code,
        message=message,
        headers={"Cache-Control": "no-store"},
    )


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class TrialVault:
    def __init__(self, key: str) -> None:
        self.cipher = Fernet(key.encode())
        self.hash_key = hashlib.sha256(key.encode()).digest()

    def seal(self, identifier: UUID, purpose: str, values: dict[str, object]) -> str:
        return self.cipher.encrypt(
            json.dumps(
                {"session": str(identifier), "purpose": purpose, "values": values}
            ).encode()
        ).decode()

    def read(
        self, identifier: UUID, purpose: str, value: str, ttl: int | None = None
    ) -> dict[str, Any]:
        try:
            data = json.loads(self.cipher.decrypt(value.encode(), ttl=ttl))
            if (
                data["session"] != str(identifier)
                or data["purpose"] != purpose
                or not isinstance(data["values"], dict)
            ):
                raise ValueError
            return dict(data["values"])
        except (InvalidToken, KeyError, ValueError, TypeError, UnicodeError):
            raise failure(
                "GHL_TRIAL_SELECTION_EXPIRED",
                "Refresh available times and select your appointment again.",
            ) from None

    def fingerprint(self, data: BookingInput) -> str:
        return hmac.new(
            self.hash_key, data.model_dump_json().encode(), hashlib.sha256
        ).hexdigest()


class GhlTrialService:
    def __init__(self, sessions: sessionmaker[Session], settings: ApiSettings) -> None:
        self.sessions = sessions
        self.settings = settings
        self.factory = open_trial_provider

    @property
    def vault(self) -> TrialVault:
        key = self.settings.ghl_trial_token_encryption_key
        if key is None:
            raise failure("GHL_TRIAL_DISABLED", "This demo is not available yet.", 404)
        return TrialVault(key.get_secret_value())

    @contextmanager
    def guard(self, token: str) -> Iterator[None]:
        with self.sessions() as session, session.begin():
            if not session.scalar(
                text("SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 0))"),
                {"key": "hvacline.ghl-trial:" + digest(token)},
            ):
                raise failure(
                    "GHL_TRIAL_BUSY",
                    "An operation is in progress. Check status before trying again.",
                )
            with job_budget(25):
                yield

    def load(self, token: str) -> GhlTrialSession:
        expired = False
        with self.sessions() as session, session.begin():
            row = session.scalar(
                select(GhlTrialSession).where(
                    GhlTrialSession.token_hash == digest(token)
                )
            )
            if row is None:
                raise failure(
                    "GHL_TRIAL_SESSION_REQUIRED",
                    "Open the demo again to start a private session.",
                    401,
                )
            now = datetime.now(UTC)
            if row.expires_at <= now:
                row.credential = row.oauth_state_hash = None
                row.state = "DISCONNECTED"
                expired = True
            else:
                if row.window_started_at <= now - timedelta(minutes=1):
                    row.window_started_at, row.requests = now, 0
                if row.requests >= 60:
                    raise failure(
                        "GHL_TRIAL_RATE_LIMITED",
                        "Please wait a minute before trying again.",
                        429,
                    )
                row.requests += 1
            session.flush()
            session.expunge(row)
        if expired:
            raise failure(
                "GHL_TRIAL_EXPIRED",
                "Your private demo session has expired. Its connection is closed.",
                410,
            )
        return row

    def change(self, row: GhlTrialSession, **values: object) -> None:
        with self.sessions() as session, session.begin():
            session.execute(
                update(GhlTrialSession)
                .where(GhlTrialSession.id == row.id)
                .values(**values)
            )
        for key, value in values.items():
            setattr(row, key, value)

    def booking(self, row: GhlTrialSession) -> GhlTrialBooking | None:
        with self.sessions() as session:
            result = session.scalar(
                select(GhlTrialBooking).where(GhlTrialBooking.session_id == row.id)
            )
            if result is not None:
                session.expunge(result)
            return result

    def change_booking(self, row: GhlTrialBooking, **values: object) -> None:
        with self.sessions() as session, session.begin():
            session.execute(
                update(GhlTrialBooking)
                .where(GhlTrialBooking.id == row.id)
                .values(**values)
            )
        for key, value in values.items():
            setattr(row, key, value)

    def count(self, column: str) -> None:
        today = datetime.now(UTC).date()
        with self.sessions() as session, session.begin():
            session.execute(
                insert(GhlTrialDaily).values(day=today).on_conflict_do_nothing()
            )
            field = getattr(GhlTrialDaily, column)
            session.execute(
                update(GhlTrialDaily)
                .where(GhlTrialDaily.day == today)
                .values({column: field + 1})
            )

    def view(self, row: GhlTrialSession) -> dict[str, object]:
        booking = self.booking(row)
        receipt: dict[str, object] | None = None
        if booking is not None:
            receipt = {
                "reference": str(booking.id),
                "state": booking.state,
                "calendar_name": booking.calendar_name,
                "starts_at": booking.starts_at.isoformat(),
                "ends_at": booking.ends_at.isoformat(),
                "timezone": row.timezone,
                "error_code": booking.error_code,
            }
        return {
            "state": row.state,
            "expires_at": row.expires_at.isoformat(),
            "location_name": row.location_name,
            "timezone": row.timezone,
            "booking": receipt,
        }

    def start(self, token: str) -> dict[str, object]:
        with self.guard(token):
            with self.sessions() as session, session.begin():
                existing = session.scalar(
                    select(GhlTrialSession.id).where(
                        GhlTrialSession.token_hash == digest(token)
                    )
                )
                if existing is None:
                    now = datetime.now(UTC)
                    session.execute(
                        insert(GhlTrialDaily)
                        .values(day=now.date())
                        .on_conflict_do_nothing()
                    )
                    daily = session.get(GhlTrialDaily, now.date(), with_for_update=True)
                    if (
                        daily is None
                        or daily.started >= self.settings.ghl_trial_daily_limit
                    ):
                        raise failure(
                            "GHL_TRIAL_DAILY_LIMIT",
                            "The demo has reached its daily limit. Please try again tomorrow.",
                            429,
                        )
                    daily.started += 1
                    session.add(
                        GhlTrialSession(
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
            row = self.load(token)
            if row.state == "CONNECTED" and not row.timezone:
                self.finish_location(row)
            return self.view(row)

    def authorize(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            if (
                row.state not in {"READY", "AUTHORIZING"}
                or self.booking(row) is not None
            ):
                raise failure(
                    "GHL_TRIAL_ALREADY_CONNECTED",
                    "Continue the current demo or disconnect it.",
                )
            state = secrets.token_urlsafe(32)
            self.change(
                row,
                state="AUTHORIZING",
                oauth_state_hash=digest(state),
                oauth_expires_at=datetime.now(UTC) + timedelta(minutes=10),
            )
            return {
                "url": "https://marketplace.gohighlevel.com/v2/oauth/chooselocation?"
                + urlencode(
                    {
                        "response_type": "code",
                        "loginWindowOpenMode": "self",
                        "client_id": self.settings.ghl_trial_client_id,
                        "redirect_uri": self.settings.ghl_trial_redirect_uri,
                        "scope": " ".join(sorted(INSTALL_SCOPES)),
                        "state": state,
                    }
                )
            }

    def store_credential(
        self, row: GhlTrialSession, credential: OAuthCredential
    ) -> None:
        required = SCOPES if credential.userType == "Location" else INSTALL_SCOPES
        if not required <= set(credential.scope.split()):
            raise failure(
                "GHL_TRIAL_SCOPES_MISSING",
                "GHL did not grant the permissions needed for this demo.",
            )
        if credential.userType == "Location" and credential.locationId is None:
            raise GhlError("GHL_LOCATION_MISMATCH")
        if credential.userType == "Company" and credential.companyId is None:
            raise GhlError("GHL_LOCATION_MISMATCH")
        self.change(
            row,
            credential=self.vault.seal(
                row.id,
                "credential",
                {
                    "token": credential.access_token.get_secret_value(),
                    "location": credential.locationId,
                    "company": credential.companyId,
                },
            ),
            credential_expires_at=min(
                row.expires_at,
                datetime.now(UTC) + timedelta(seconds=credential.expires_in),
            ),
            company_id=credential.companyId,
            location_id=credential.locationId,
            state="CHOOSE_LOCATION"
            if credential.userType == "Company"
            else "CONNECTED",
        )

    def provider_token(self, row: GhlTrialSession) -> str:
        now = datetime.now(UTC)
        if row.blocked_until is not None and row.blocked_until > now:
            raise failure(
                "GHL_TRIAL_PROVIDER_COOLDOWN",
                "GoHighLevel asked us to wait. Please check again later.",
                429,
            )
        if (
            row.state not in {"CHOOSE_LOCATION", "CONNECTED"}
            or row.credential is None
            or row.credential_expires_at is None
            or row.credential_expires_at <= now
        ):
            raise failure(
                "GHL_TRIAL_CONNECT_REQUIRED",
                "Connect your GHL account before continuing.",
            )
        values = self.vault.read(row.id, "credential", row.credential)
        if (
            values.get("location") != row.location_id
            or values.get("company") != row.company_id
            or not isinstance(values.get("token"), str)
        ):
            raise failure(
                "GHL_TRIAL_CONNECT_REQUIRED",
                "The connection could not be read. Please disconnect it.",
            )
        return str(values["token"])

    @contextmanager
    def provider(self, row: GhlTrialSession) -> Iterator[TrialProvider]:
        token = self.provider_token(row)
        try:
            with self.factory(token, row.location_id or "") as provider:
                yield provider
        except GhlError as error:
            if error.code == "GHL_RATE_LIMITED":
                self.change(
                    row,
                    blocked_until=datetime.now(UTC)
                    + timedelta(seconds=max(60, error.retry_after)),
                )
            if error.connection_error:
                self.change(
                    row, credential=None, oauth_state_hash=None, state="DISCONNECTED"
                )
            raise

    def finish_location(self, row: GhlTrialSession) -> None:
        with self.provider(row) as provider:
            name, timezone = provider.location()
        first = row.connected_at is None
        self.change(
            row,
            location_name=name,
            timezone=timezone,
            connected_at=row.connected_at or datetime.now(UTC),
        )
        if first:
            self.count("connected")

    def callback(self, token: str, data: CallbackInput) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            if (
                row.state != "AUTHORIZING"
                or row.oauth_state_hash is None
                or not secrets.compare_digest(row.oauth_state_hash, digest(data.state))
                or row.oauth_expires_at is None
                or row.oauth_expires_at <= datetime.now(UTC)
            ):
                raise failure(
                    "GHL_TRIAL_OAUTH_STATE_INVALID",
                    "Approval expired or belongs to another browser. Start approval again.",
                )
            self.change(
                row, oauth_state_hash=None, oauth_expires_at=None, state="READY"
            )
            if data.denied or data.code is None:
                return self.view(row)
            try:
                with self.factory("", "") as provider:
                    secret = self.settings.ghl_trial_client_secret
                    if secret is None:
                        raise GhlError("GHL_OAUTH_EXCHANGE_FAILED")
                    credential = provider.exchange(
                        code=data.code.get_secret_value(),
                        client_id=self.settings.ghl_trial_client_id or "",
                        client_secret=secret.get_secret_value(),
                        redirect_uri=self.settings.ghl_trial_redirect_uri or "",
                    )
                self.store_credential(row, credential)
                if row.state == "CONNECTED":
                    self.finish_location(row)
            except (GhlError, JobDeadlineExceeded, ApiError):
                self.change(
                    row,
                    credential=None,
                    state="READY",
                    location_id=None,
                    company_id=None,
                )
                raise
            return self.view(row)

    def locations(self, token: str, page: str | None = None) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            if row.state != "CHOOSE_LOCATION" or row.company_id is None:
                raise failure(
                    "GHL_TRIAL_LOCATION_NOT_REQUIRED",
                    "Continue with the selected GHL account.",
                )
            with self.provider(row) as provider:
                return dict(
                    provider.installed_locations(
                        row.company_id, self.settings.ghl_trial_app_id or "", page
                    )
                )

    def choose_location(self, token: str, identifier: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            if row.state != "CHOOSE_LOCATION" or row.company_id is None:
                raise failure(
                    "GHL_TRIAL_LOCATION_NOT_REQUIRED",
                    "Continue with the selected GHL account.",
                )
            found = False
            with self.provider(row) as provider:
                page: str | None = None
                for _ in range(10):
                    result = provider.installed_locations(
                        row.company_id, self.settings.ghl_trial_app_id or "", page
                    )
                    if any(item["id"] == identifier for item in result["locations"]):
                        found = True
                        break
                    page = result["next_page"]
                    if not page:
                        break
                if not found:
                    raise failure(
                        "GHL_TRIAL_LOCATION_FORBIDDEN",
                        "Select an installed account you can access.",
                        403,
                    )
                credential = provider.location_token(row.company_id, identifier)
            self.store_credential(row, credential)
            self.finish_location(row)
            return self.view(row)

    def require_connected(self, row: GhlTrialSession) -> None:
        if (
            row.state != "CONNECTED"
            or not row.location_id
            or not row.timezone
            or not row.location_name
        ):
            raise failure(
                "GHL_TRIAL_CONNECT_REQUIRED",
                "Complete GHL approval and account selection first.",
            )
        if self.booking(row) is not None:
            raise failure(
                "GHL_TRIAL_ALREADY_ATTEMPTED",
                "Check the existing appointment result before continuing.",
            )

    def calendars(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            self.require_connected(row)
            with self.provider(row) as provider:
                calendars = provider.calendars()
            return {
                "calendars": [
                    {
                        "id": calendar.id,
                        "name": calendar.name,
                        "minutes": calendar_minutes(calendar),
                    }
                    for calendar in calendars
                ]
            }

    def availability(self, token: str, data: AvailabilityInput) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            self.require_connected(row)
            timezone = row.timezone or "UTC"
            today = datetime.now(ZoneInfo(timezone)).date()
            if not today <= data.day <= today + timedelta(days=60):
                raise failure(
                    "GHL_TRIAL_DATE_INVALID", "Choose a date within the next 60 days."
                )
            with self.provider(row) as provider:
                calendar = provider.calendar(data.calendar_id)
                minutes = calendar_minutes(calendar)
                slots = provider.free_slots(data.calendar_id, data.day, timezone)
            return {
                "timezone": timezone,
                "calendar_name": calendar.name,
                "minutes": minutes,
                "slots": [
                    {
                        "starts_at": start.isoformat(),
                        "ends_at": (start + timedelta(minutes=minutes)).isoformat(),
                        "selection": self.vault.seal(
                            row.id,
                            "selection",
                            {
                                "calendar": calendar.id,
                                "name": calendar.name,
                                "location": row.location_id,
                                "starts_at": start.isoformat(),
                                "minutes": minutes,
                                "timezone": timezone,
                            },
                        ),
                    }
                    for start in sorted(slots)
                    if start > datetime.now(UTC)
                ],
            }

    def confirm(self, token: str, data: BookingInput) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            existing = self.booking(row)
            fingerprint = self.vault.fingerprint(data)
            if existing is not None:
                if existing.request_id != data.request_id or not hmac.compare_digest(
                    existing.fingerprint, fingerprint
                ):
                    raise failure(
                        "GHL_TRIAL_ALREADY_ATTEMPTED",
                        "A booking attempt already exists. Check its status "
                        "instead of submitting another.",
                    )
                return self.view(row)
            self.require_connected(row)
            selection = self.vault.read(row.id, "selection", data.selection, ttl=300)
            if (
                selection.get("location") != row.location_id
                or selection.get("timezone") != row.timezone
            ):
                raise failure(
                    "GHL_TRIAL_SELECTION_INVALID",
                    "Refresh available times and select again.",
                )
            starts_at = datetime.fromisoformat(selection["starts_at"])
            calendar_id = str(selection["calendar"])
            with self.provider(row) as provider:
                calendar = provider.calendar(calendar_id)
                minutes = calendar_minutes(calendar)
                if (
                    minutes != selection["minutes"]
                    or calendar.name != selection["name"]
                    or starts_at <= datetime.now(UTC)
                ):
                    raise failure(
                        "GHL_TRIAL_SELECTION_EXPIRED",
                        "The calendar changed. Refresh available times.",
                    )
                day = starts_at.astimezone(ZoneInfo(row.timezone or "UTC")).date()
                if starts_at not in provider.free_slots(
                    calendar_id, day, row.timezone or "UTC"
                ):
                    raise failure(
                        "GHL_TRIAL_SLOT_UNAVAILABLE",
                        "That time is no longer available. Choose another slot.",
                    )
                contact_id = provider.match_contact(str(data.email), None)
                booking = GhlTrialBooking(
                    id=uuid4(),
                    session_id=row.id,
                    request_id=data.request_id,
                    fingerprint=fingerprint,
                    state="PREPARING",
                    calendar_id=calendar_id,
                    calendar_name=calendar.name,
                    starts_at=starts_at,
                    ends_at=starts_at + timedelta(minutes=minutes),
                    contact_id=contact_id,
                    created_at=datetime.now(UTC),
                )
                with self.sessions() as session, session.begin():
                    session.add(booking)
                    session.flush()
                    session.expunge(booking)
                try:
                    if contact_id is None:
                        self.change_booking(booking, state="CONTACT_CREATING")
                        contact_id = provider.create_contact(
                            {"name": data.name, "email": str(data.email)}
                        )
                        self.change_booking(
                            booking, contact_id=contact_id, state="PREPARING"
                        )
                    self.change_booking(booking, state="APPOINTMENT_CREATING")
                    identifier = provider.create_test_appointment(
                        booking.id,
                        calendar_id,
                        contact_id,
                        booking.starts_at,
                        booking.ends_at,
                    )
                    self.change_booking(
                        booking, appointment_id=identifier, state="UNKNOWN"
                    )
                    self.verify(row, booking, provider)
                except (GhlError, JobDeadlineExceeded) as error:
                    ambiguous = (
                        isinstance(error, JobDeadlineExceeded)
                        or error.ambiguous
                        or booking.appointment_id is not None
                    )
                    state = "FAILED"
                    if ambiguous:
                        state = (
                            "CONTACT_UNKNOWN"
                            if booking.state == "CONTACT_CREATING"
                            else "UNKNOWN"
                        )
                    self.change_booking(
                        booking,
                        state=state,
                        error_code=error.code
                        if isinstance(error, GhlError)
                        else "GHL_TRIAL_TIMEOUT",
                    )
                    if isinstance(error, GhlError) and error.code == "GHL_RATE_LIMITED":
                        self.change(
                            row,
                            blocked_until=datetime.now(UTC)
                            + timedelta(seconds=max(60, error.retry_after)),
                        )
                    if isinstance(error, GhlError) and error.connection_error:
                        self.change(
                            row,
                            credential=None,
                            oauth_state_hash=None,
                            state="DISCONNECTED",
                        )
                    return self.view(row)
            return self.view(row)

    def verify(
        self, row: GhlTrialSession, booking: GhlTrialBooking, provider: TrialProvider
    ) -> None:
        if not booking.appointment_id or not booking.contact_id or not row.location_id:
            raise GhlError("GHL_TRIAL_READBACK_MISMATCH")
        appointment = provider.appointment(booking.appointment_id)
        verify_appointment(
            appointment,
            location_id=row.location_id,
            calendar_id=booking.calendar_id,
            contact_id=booking.contact_id,
            identifier=booking.id,
            starts_at=booking.starts_at,
            ends_at=booking.ends_at,
        )
        with self.sessions() as session, session.begin():
            session.execute(
                update(GhlTrialBooking)
                .where(GhlTrialBooking.id == booking.id)
                .values(state="CONFIRMED", error_code=None)
            )
            session.execute(
                update(GhlTrialSession)
                .where(GhlTrialSession.id == row.id)
                .values(state="BOOKED", credential=None, oauth_state_hash=None)
            )
            today = datetime.now(UTC).date()
            session.execute(
                insert(GhlTrialDaily).values(day=today).on_conflict_do_nothing()
            )
            session.execute(
                update(GhlTrialDaily)
                .where(GhlTrialDaily.day == today)
                .values(booked=GhlTrialDaily.booked + 1)
            )
        row.state, row.credential = "BOOKED", None

    def reconcile(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            booking = self.booking(row)
            if booking is None or booking.state in {
                "CONFIRMED",
                "FAILED",
                "CONTACT_UNKNOWN",
                "CONTACT_CREATING",
                "PREPARING",
            }:
                return self.view(row)
            with self.provider(row) as provider:
                if booking.appointment_id is None:
                    identifier = provider.find_test_appointment(
                        booking.id,
                        booking.calendar_id,
                        booking.starts_at,
                        booking.ends_at,
                    )
                    if identifier is None:
                        return self.view(row)
                    self.change_booking(
                        booking, appointment_id=identifier, state="UNKNOWN"
                    )
                self.verify(row, booking, provider)
            return self.view(row)

    def disconnect(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            self.change(
                row,
                credential=None,
                oauth_state_hash=None,
                oauth_expires_at=None,
                state="DISCONNECTED",
            )
            return self.view(row)

    def complete(self, token: str) -> dict[str, object]:
        with self.guard(token):
            row = self.load(token)
            booking = self.booking(row)
            if booking is None or booking.state != "CONFIRMED":
                raise failure(
                    "GHL_TRIAL_NOT_BOOKED", "The appointment has not been verified."
                )
            if row.completed_at is None:
                self.change(row, completed_at=datetime.now(UTC))
                self.count("completed")
            return self.view(row)
