from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

CalendarId = Annotated[
    str,
    StringConstraints(min_length=1, max_length=1024, pattern=r"^[^\x00-\x20\x7f]+$"),
]


class TrialInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class CallbackInput(TrialInput):
    state: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    code: SecretStr | None = Field(default=None, min_length=1, max_length=4096)
    denied: bool = False


class AvailabilityInput(TrialInput):
    calendar_id: CalendarId
    day: date


class BookingInput(TrialInput):
    request_id: UUID
    selection: str = Field(min_length=1, max_length=4096)
    confirmed: Literal[True]
