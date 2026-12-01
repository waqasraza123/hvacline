import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Literal, TypedDict
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from pydantic import BaseModel, Field, SecretStr, TypeAdapter, ValidationError

from insurance_operations.external_failures import provider_stream
from insurance_operations.ghl.provider import (
    API_ORIGIN,
    API_VERSION,
    GhlClient,
    GhlError,
    RemoteAppointment,
    RemoteCalendar,
    retry_delay,
)
from insurance_operations.ghl.schemas import GhlId
from insurance_operations.job_execution import (
    current_job_budget,
    job_budget,
    provider_client,
)


class LocationPage(TypedDict):
    locations: list[dict[str, str]]
    next_page: str | None


def remote_id(value: object) -> str:
    adapter: TypeAdapter[str] = TypeAdapter(GhlId)
    try:
        return adapter.validate_python(value)
    except ValidationError:
        raise GhlError("GHL_RESPONSE_INVALID", ambiguous=True) from None


class OAuthCredential(BaseModel):
    access_token: SecretStr = Field(min_length=1, max_length=16384)
    expires_in: int = Field(gt=0, le=31_536_000)
    scope: str = Field(max_length=8192)
    userType: Literal["Location", "Company"]
    locationId: GhlId | None = None
    companyId: GhlId | None = None


def trial_title(identifier: UUID) -> str:
    return f"HVACline test appointment {identifier}"


def calendar_minutes(calendar: RemoteCalendar) -> int:
    minutes = calendar.slotDuration * (
        60 if calendar.slotDurationUnit == "hours" else 1
    )
    calendar.require_duration(minutes)
    if minutes > 480:
        raise GhlError("GHL_CALENDAR_CONFIGURATION_INVALID")
    return minutes


def verify_appointment(
    appointment: RemoteAppointment,
    *,
    location_id: str,
    calendar_id: str,
    contact_id: str,
    identifier: UUID,
    starts_at: datetime,
    ends_at: datetime,
) -> None:
    if (
        appointment.locationId != location_id
        or appointment.calendarId != calendar_id
        or appointment.contactId != contact_id
        or appointment.title != trial_title(identifier)
        or appointment.startTime != starts_at
        or appointment.endTime != ends_at
        or appointment.appointmentStatus != "confirmed"
        or appointment.deleted
        or appointment.isRecurring
    ):
        raise GhlError("GHL_TRIAL_READBACK_MISMATCH")


class TrialProvider(GhlClient):
    def form(
        self, path: str, values: dict[str, str], *, authorized: bool = False
    ) -> dict[str, object]:
        headers = {"Version": API_VERSION, "Accept": "application/json"}
        if authorized:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            with provider_stream(
                "gohighlevel",
                self.client,
                "POST",
                API_ORIGIN + path,
                headers=headers,
                data=values,
                follow_redirects=False,
                timeout=8,
            ) as response:
                if response.status_code == 429:
                    raise GhlError(
                        "GHL_RATE_LIMITED",
                        retryable=True,
                        retry_after=retry_delay(response.headers.get("Retry-After")),
                    )
                if response.status_code != 200:
                    raise GhlError("GHL_OAUTH_EXCHANGE_FAILED", connection_error=True)
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 65_536:
                        raise GhlError("GHL_RESPONSE_INVALID")
                result = json.loads(raw)
                if not isinstance(result, dict):
                    raise ValueError
                return result
        except (ValueError, UnicodeError):
            raise GhlError("GHL_RESPONSE_INVALID") from None
        except httpx.HTTPError:
            raise GhlError("GHL_OAUTH_EXCHANGE_FAILED", connection_error=True) from None

    def exchange(
        self, *, code: str, client_id: str, client_secret: str, redirect_uri: str
    ) -> OAuthCredential:
        data = self.form(
            "/oauth/token",
            {
                "grant_type": "authorization_code",
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
            },
        )
        try:
            return OAuthCredential.model_validate(data)
        except ValidationError:
            raise GhlError("GHL_RESPONSE_INVALID") from None

    def installed_locations(
        self, company_id: str, app_id: str, page: str | None = None
    ) -> LocationPage:
        params: dict[str, str | int] = {
            "companyId": company_id,
            "appId": app_id,
            "isInstalled": "true",
            "restrictToUserLocations": "true",
            "pageSize": 100,
        }
        if page:
            params["pageToken"] = page
        data = self.request("GET", "/oauth/installed-locations", params=params)
        rows = data.get("items")
        pagination = data.get("pagination")
        if (
            not isinstance(rows, list)
            or len(rows) > 100
            or not isinstance(pagination, dict)
        ):
            raise GhlError("GHL_RESPONSE_INVALID")
        locations: list[dict[str, str]] = []
        for row in rows:
            if not isinstance(row, dict) or row.get("isInstalled") is not True:
                raise GhlError("GHL_RESPONSE_INVALID")
            identifier, name = row.get("_id"), row.get("name")
            if (
                not isinstance(identifier, str)
                or not isinstance(name, str)
                or len(name) > 500
            ):
                raise GhlError("GHL_RESPONSE_INVALID")
            locations.append({"id": remote_id(identifier), "name": name})
        next_page = (
            pagination.get("nextPageToken") if pagination.get("hasNextPage") else None
        )
        if next_page is not None and (
            not isinstance(next_page, str) or len(next_page) > 4096
        ):
            raise GhlError("GHL_RESPONSE_INVALID")
        if pagination.get("hasNextPage") and not next_page:
            raise GhlError("GHL_RESPONSE_INVALID")
        return {"locations": locations, "next_page": next_page}

    def location_token(self, company_id: str, location_id: str) -> OAuthCredential:
        data = self.form(
            "/oauth/location-token",
            {
                "companyId": company_id,
                "locationId": location_id,
            },
            authorized=True,
        )
        try:
            credential = OAuthCredential.model_validate(
                {**data, "userType": "Location"}
            )
        except ValidationError:
            raise GhlError("GHL_RESPONSE_INVALID") from None
        if credential.locationId != location_id:
            raise GhlError("GHL_LOCATION_MISMATCH")
        return credential

    def location(self) -> tuple[str, str]:
        data = self.request("GET", f"/locations/{self.location_id}").get("location")
        if not isinstance(data, dict) or data.get("id") != self.location_id:
            raise GhlError("GHL_LOCATION_MISMATCH")
        name, timezone = data.get("name"), data.get("timezone")
        if (
            not isinstance(name, str)
            or len(name) > 500
            or not isinstance(timezone, str)
        ):
            raise GhlError("GHL_RESPONSE_INVALID")
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise GhlError("GHL_TRIAL_TIMEZONE_INVALID") from None
        return name, timezone

    def calendars(self) -> list[RemoteCalendar]:
        data = self.request(
            "GET", "/calendars", params={"locationId": self.location_id}
        )
        rows = data.get("calendars")
        if not isinstance(rows, list) or len(rows) > 500:
            raise GhlError("GHL_RESPONSE_INVALID")
        calendars: list[RemoteCalendar] = []
        for row in rows:
            if not isinstance(row, dict) or row.get("locationId") != self.location_id:
                raise GhlError("GHL_LOCATION_MISMATCH")
            if (
                row.get("isActive") is not True
                or row.get("calendarType") not in {"personal", "round_robin", "event"}
                or row.get("durationOptions")
            ):
                continue
            try:
                calendar = RemoteCalendar.model_validate(row)
            except ValidationError:
                raise GhlError("GHL_RESPONSE_INVALID") from None
            if calendar.locationId != self.location_id:
                raise GhlError("GHL_LOCATION_MISMATCH")
            try:
                calendar_minutes(calendar)
            except GhlError:
                continue
            calendars.append(calendar)
        return calendars

    def create_test_appointment(
        self,
        identifier: UUID,
        calendar_id: str,
        contact_id: str,
        starts_at: datetime,
        ends_at: datetime,
    ) -> str:
        data = self.request(
            "POST",
            "/calendars/events/appointments",
            creating=True,
            body={
                "locationId": self.location_id,
                "calendarId": calendar_id,
                "contactId": contact_id,
                "title": trial_title(identifier),
                "startTime": starts_at.isoformat(),
                "endTime": ends_at.isoformat(),
                "appointmentStatus": "confirmed",
                "toNotify": False,
                "ignoreDateRange": False,
                "ignoreFreeSlotValidation": False,
            },
        )
        identifier_value = data.get("id")
        if (
            not isinstance(identifier_value, str)
            or not identifier_value
            or len(identifier_value) > 200
        ):
            raise GhlError("GHL_RESPONSE_INVALID", ambiguous=True)
        return remote_id(identifier_value)

    def find_test_appointment(
        self, identifier: UUID, calendar_id: str, starts_at: datetime, ends_at: datetime
    ) -> str | None:
        data = self.request(
            "GET",
            "/calendars/events",
            params={
                "locationId": self.location_id,
                "calendarId": calendar_id,
                "startTime": str(int(starts_at.astimezone(UTC).timestamp() * 1000)),
                "endTime": str(int(ends_at.astimezone(UTC).timestamp() * 1000)),
            },
        )
        rows = data.get("events")
        if not isinstance(rows, list) or len(rows) > 1000:
            raise GhlError("GHL_RESPONSE_INVALID")
        matches = [
            row
            for row in rows
            if isinstance(row, dict) and row.get("title") == trial_title(identifier)
        ]
        if len(matches) > 1:
            raise GhlError("GHL_TRIAL_READBACK_MISMATCH")
        if not matches:
            return None
        result = matches[0].get("id")
        if not isinstance(result, str) or not result or len(result) > 200:
            raise GhlError("GHL_RESPONSE_INVALID")
        return remote_id(result)


@contextmanager
def open_trial_provider(token: str, location_id: str) -> Iterator[TrialProvider]:
    active = current_job_budget.get()
    seconds = min(20.0, active.remaining()) if active else 20.0
    with job_budget(seconds), provider_client() as client:
        yield TrialProvider(client, token, location_id)
