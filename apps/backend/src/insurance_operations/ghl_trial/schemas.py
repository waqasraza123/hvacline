from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
)

from insurance_operations.ghl.schemas import GhlId

TrialName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=120,
        pattern=r"^[^\x00-\x1f\x7f]+$",
    ),
]


class TrialInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class CallbackInput(TrialInput):
    state: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    code: SecretStr | None = Field(default=None, max_length=4096)
    denied: bool = False


class LocationInput(TrialInput):
    location_id: GhlId


class AvailabilityInput(TrialInput):
    calendar_id: GhlId
    day: date


class BookingInput(TrialInput):
    request_id: UUID
    selection: str = Field(min_length=1, max_length=4096)
    name: TrialName
    email: EmailStr = Field(max_length=254)
    confirmed: Literal[True]
