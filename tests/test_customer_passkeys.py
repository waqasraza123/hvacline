import json

import pytest
from pydantic import ValidationError
from webauthn.helpers import bytes_to_base64url

from insurance_operations.customer_access.passkeys import (
    PasskeyResponseInput,
    credential_client_data,
)
from insurance_operations.errors import ApiError


@pytest.mark.parametrize(
    "client_data",
    [
        {"crossOrigin": True},
        {"crossOrigin": "false"},
        {"topOrigin": "https://other.example.test"},
    ],
)
def test_rejects_cross_origin_and_embedded_ceremonies(client_data: dict) -> None:
    credential = {
        "response": {
            "clientDataJSON": bytes_to_base64url(json.dumps(client_data).encode())
        }
    }
    with pytest.raises(ApiError):
        credential_client_data(credential)


@pytest.mark.parametrize(
    "credential", [{}, {"response": []}, {"response": {"clientDataJSON": "%%%"}}]
)
def test_malformed_client_data_is_an_authentication_failure(credential: dict) -> None:
    with pytest.raises(ApiError):
        credential_client_data(credential)


def test_bounds_credential_responses_and_rejects_extra_input() -> None:
    with pytest.raises(ValidationError):
        PasskeyResponseInput(credential={"oversized": "a" * 65_536})
    with pytest.raises(ValidationError):
        PasskeyResponseInput.model_validate(
            {"credential": {}, "account_id": "untrusted"}
        )
