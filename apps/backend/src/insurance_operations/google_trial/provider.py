import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from urllib.parse import quote
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from pydantic import BaseModel, Field, SecretStr, ValidationError

from insurance_operations.external_failures import provider_stream
from insurance_operations.google_trial.configuration import SCOPES
from insurance_operations.job_execution import provider_client

API = "https://www.googleapis.com/calendar/v3"


class GoogleTrialError(Exception):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class Credential(BaseModel):
    access_token: SecretStr = Field(min_length=1, max_length=16384)
    expires_in: int = Field(gt=0, le=86400)
    token_type: str
    scope: str = Field(max_length=8192)


class Calendar(BaseModel):
    id: str = Field(min_length=1, max_length=1024)
    summary: str = Field(min_length=1, max_length=500)
    timeZone: str = Field(min_length=1, max_length=100)
    accessRole: str
    deleted: bool = False

    def require_owner(self) -> None:
        if self.accessRole != "owner" or self.deleted:
            raise GoogleTrialError("CALENDAR_UNAVAILABLE")
        try:
            ZoneInfo(self.timeZone)
        except (ValueError, ZoneInfoNotFoundError):
            raise GoogleTrialError("CALENDAR_TIMEZONE_INVALID") from None


def event_id(identifier: UUID) -> str:
    return "hvacline" + identifier.hex


def event_title(identifier: UUID) -> str:
    return f"HVACline test appointment {identifier}"


def instant(value: object) -> datetime:
    try:
        if not isinstance(value, str):
            raise ValueError
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError
        return result.astimezone(UTC)
    except ValueError:
        raise GoogleTrialError("RESPONSE_INVALID") from None


def verify_event(
    value: dict[str, object], identifier: UUID, starts_at: datetime, ends_at: datetime
) -> None:
    start, end = value.get("start"), value.get("end")
    extended = value.get("extendedProperties")
    private = extended.get("private") if isinstance(extended, dict) else None
    if (
        value.get("id") != event_id(identifier)
        or value.get("summary") != event_title(identifier)
        or value.get("status") != "confirmed"
        or not isinstance(start, dict)
        or not isinstance(end, dict)
        or instant(start.get("dateTime")) != starts_at
        or instant(end.get("dateTime")) != ends_at
        or private != {"hvaclineTrial": str(identifier)}
        or value.get("recurrence")
        or value.get("recurringEventId")
        or value.get("attendees")
    ):
        raise GoogleTrialError("READBACK_MISMATCH")


class GoogleTrialProvider:
    def __init__(self, client: httpx.Client, token: str = "") -> None:
        self.client = client
        self.token = token

    def request(
        self,
        method: str,
        url: str,
        *,
        body: dict[str, object] | None = None,
        form: dict[str, str] | None = None,
        params: dict[str, str | int] | None = None,
        optional: bool = False,
    ) -> dict[str, object] | None:
        try:
            with provider_stream(
                "google_calendar",
                self.client,
                method,
                url,
                headers={"Authorization": "Bearer " + self.token} if self.token else {},
                json=body,
                data=form,
                params=params,
                timeout=8,
                follow_redirects=False,
            ) as response:
                if optional and response.status_code == 404:
                    return None
                if response.status_code in {401, 403}:
                    raise GoogleTrialError("ACCESS_REQUIRED")
                if response.status_code == 429:
                    raise GoogleTrialError("RATE_LIMITED")
                if not 200 <= response.status_code < 300:
                    raise GoogleTrialError("PROVIDER_UNAVAILABLE")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 524_288:
                        raise GoogleTrialError("RESPONSE_INVALID")
                value = json.loads(raw)
                if not isinstance(value, dict):
                    raise ValueError
                return value
        except httpx.HTTPError:
            raise GoogleTrialError("PROVIDER_UNAVAILABLE") from None
        except (ValueError, UnicodeError):
            raise GoogleTrialError("RESPONSE_INVALID") from None

    def exchange(self, values: dict[str, str]) -> Credential:
        try:
            value = Credential.model_validate(
                self.request("POST", "https://oauth2.googleapis.com/token", form=values)
            )
        except ValidationError:
            raise GoogleTrialError("RESPONSE_INVALID") from None
        if value.token_type.lower() != "bearer" or not SCOPES <= set(
            value.scope.split()
        ):
            raise GoogleTrialError("SCOPES_MISSING")
        return value

    def calendars(self) -> list[Calendar]:
        result: list[Calendar] = []
        page: str | None = None
        for _ in range(10):
            params: dict[str, str | int] = {"minAccessRole": "owner", "maxResults": 100}
            if page:
                params["pageToken"] = page
            value = self.request("GET", API + "/users/me/calendarList", params=params)
            items = value.get("items") if value else None
            if not isinstance(items, list):
                raise GoogleTrialError("RESPONSE_INVALID")
            try:
                for item in items:
                    calendar = Calendar.model_validate(item)
                    if calendar.accessRole == "owner" and not calendar.deleted:
                        calendar.require_owner()
                        result.append(calendar)
            except ValidationError:
                raise GoogleTrialError("RESPONSE_INVALID") from None
            if len(result) > 1000:
                raise GoogleTrialError("CALENDAR_LIMIT")
            next_page = value.get("nextPageToken") if value else None
            if next_page is None:
                return result
            if not isinstance(next_page, str) or not 0 < len(next_page) <= 4096:
                raise GoogleTrialError("RESPONSE_INVALID")
            page = next_page
        raise GoogleTrialError("CALENDAR_LIMIT")

    def calendar(self, identifier: str) -> Calendar:
        try:
            value = Calendar.model_validate(
                self.request(
                    "GET", API + "/users/me/calendarList/" + quote(identifier, safe="")
                )
            )
        except ValidationError:
            raise GoogleTrialError("RESPONSE_INVALID") from None
        value.require_owner()
        if value.id != identifier:
            raise GoogleTrialError("CALENDAR_UNAVAILABLE")
        return value

    def busy(
        self, calendar: str, start: datetime, end: datetime
    ) -> list[tuple[datetime, datetime]]:
        value = self.request(
            "POST",
            API + "/freeBusy",
            body={
                "timeMin": start.isoformat(),
                "timeMax": end.isoformat(),
                "items": [{"id": calendar}],
                "calendarExpansionMax": 1,
            },
        )
        calendars = value.get("calendars") if value else None
        entry = calendars.get(calendar) if isinstance(calendars, dict) else None
        intervals = entry.get("busy") if isinstance(entry, dict) else None
        if (
            not isinstance(entry, dict)
            or entry.get("errors")
            or not isinstance(intervals, list)
        ):
            raise GoogleTrialError("AVAILABILITY_UNAVAILABLE")
        if len(intervals) > 5000:
            raise GoogleTrialError("RESPONSE_INVALID")
        result = []
        for item in intervals:
            if not isinstance(item, dict):
                raise GoogleTrialError("RESPONSE_INVALID")
            starts, ends = instant(item.get("start")), instant(item.get("end"))
            if ends <= starts:
                raise GoogleTrialError("RESPONSE_INVALID")
            result.append((starts, ends))
        return result

    def create(
        self,
        calendar: str,
        identifier: UUID,
        start: datetime,
        end: datetime,
        timezone: str,
    ) -> None:
        self.request(
            "POST",
            API + "/calendars/" + quote(calendar, safe="") + "/events",
            params={"sendUpdates": "none"},
            body={
                "id": event_id(identifier),
                "summary": event_title(identifier),
                "description": (
                    "Test appointment created with your approval in the HVACline "
                    "Google Calendar demo. You can delete this event in Google Calendar."
                ),
                "start": {"dateTime": start.isoformat(), "timeZone": timezone},
                "end": {"dateTime": end.isoformat(), "timeZone": timezone},
                "extendedProperties": {"private": {"hvaclineTrial": str(identifier)}},
                "reminders": {"useDefault": False},
                "visibility": "private",
            },
        )

    def event(self, calendar: str, identifier: str) -> dict[str, object] | None:
        return self.request(
            "GET",
            API
            + "/calendars/"
            + quote(calendar, safe="")
            + "/events/"
            + quote(identifier, safe=""),
            optional=True,
        )


@contextmanager
def open_google_provider(token: str = "") -> Iterator[GoogleTrialProvider]:
    with provider_client() as client:
        yield GoogleTrialProvider(client, token)
