import hashlib
import hmac
import json
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken

from insurance_operations.errors import ApiError
from insurance_operations.google_trial.schemas import BookingInput


def failure(code: str, message: str, status: int = 409) -> ApiError:
    return ApiError(
        status_code=status,
        code="GOOGLE_TRIAL_" + code,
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
                {
                    "session": str(identifier),
                    "purpose": purpose,
                    "values": values,
                }
            ).encode()
        ).decode()

    def read(
        self, identifier: UUID, purpose: str, value: str, ttl: int | None = None
    ) -> dict[str, object]:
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
                "VALUE_EXPIRED", "Refresh the demo and select your time again."
            ) from None

    def fingerprint(self, data: BookingInput) -> str:
        return hmac.new(
            self.hash_key, data.model_dump_json().encode(), hashlib.sha256
        ).hexdigest()
