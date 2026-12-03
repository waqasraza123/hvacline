import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import cbor2
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

from insurance_operations.customer_access.mfa_crypto import hotp
from insurance_operations.customer_access.passkeys import CustomerPasskeyService
from insurance_operations.customer_access.schemas import SignupInput
from insurance_operations.customer_access.service import CustomerAccessService
from insurance_operations.database.models.customer_account import CustomerLoginSession
from insurance_operations.database.models.customer_mfa import CustomerMfaFactor
from insurance_operations.database.models.customer_passkey import (
    CustomerPasskey,
    CustomerPasskeyChallenge,
)
from insurance_operations.database.models.identity import (
    Agency,
    AgencyMembership,
    AppUser,
)
from insurance_operations.errors import ApiError
from insurance_operations.settings import ApiSettings, DatabaseSettings

ORIGIN = "https://passkeys.example.test"
RP_ID = "passkeys.example.test"


@dataclass
class PasskeyHarness:
    access: CustomerAccessService
    service: CustomerPasskeyService
    token: str
    secret: str
    private_key: ec.EllipticCurvePrivateKey
    credential_id: bytes
    user_handle: str = ""

    def registration(self, options: dict) -> dict:
        self.user_handle = options["user"]["id"]
        numbers = self.private_key.public_key().public_numbers()
        public_key = cbor2.dumps(
            {1: 2, 3: -7, -1: 1, -2: numbers.x.to_bytes(32), -3: numbers.y.to_bytes(32)}
        )
        auth_data = (
            hashlib.sha256(RP_ID.encode()).digest()
            + b"\x45"
            + bytes(4)
            + bytes(16)
            + len(self.credential_id).to_bytes(2)
            + self.credential_id
            + public_key
        )
        return {
            "id": bytes_to_base64url(self.credential_id),
            "rawId": bytes_to_base64url(self.credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": bytes_to_base64url(
                    json.dumps(
                        {
                            "type": "webauthn.create",
                            "challenge": options["challenge"],
                            "origin": ORIGIN,
                            "crossOrigin": False,
                        }
                    ).encode()
                ),
                "attestationObject": bytes_to_base64url(
                    cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})
                ),
            },
        }

    def assertion(
        self,
        options: dict,
        *,
        origin: str = ORIGIN,
        rp_id: str = RP_ID,
        flags: int = 5,
        count: int = 1,
    ) -> dict:
        client_data = json.dumps(
            {
                "type": "webauthn.get",
                "challenge": options["challenge"],
                "origin": origin,
                "crossOrigin": False,
            }
        ).encode()
        auth_data = (
            hashlib.sha256(rp_id.encode()).digest() + bytes([flags]) + count.to_bytes(4)
        )
        signature = self.private_key.sign(
            auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256())
        )
        return {
            "id": bytes_to_base64url(self.credential_id),
            "rawId": bytes_to_base64url(self.credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": bytes_to_base64url(client_data),
                "authenticatorData": bytes_to_base64url(auth_data),
                "signature": bytes_to_base64url(signature),
                "userHandle": self.user_handle,
            },
        }

    def register(self) -> None:
        start = self.service.options("REGISTER", self.token)
        self.service.register(
            self.token, start["ceremony_token"], self.registration(start["options"])
        )


@pytest.fixture
def passkeys(
    migrated_database: Engine, database_settings: DatabaseSettings
) -> Iterator[PasskeyHarness]:
    with migrated_database.connect() as connection:
        transaction = connection.begin()
        sessions = sessionmaker(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            with sessions() as session, session.begin():
                agency = Agency(
                    name="Fictional Passkey HVAC",
                    slug=f"passkey-{uuid4()}",
                    environment_kind="DEVELOPMENT",
                )
                operator = AppUser(
                    auth_subject=uuid4(), display_name="Fictional operator"
                )
                session.add_all([agency, operator])
                session.flush()
                session.add(
                    AgencyMembership(agency_id=agency.id, app_user_id=operator.id)
                )
            settings = ApiSettings(
                _env_file=None,
                app_environment="development",
                api_host="127.0.0.1",
                api_port=8000,
                database_url=database_settings.runtime_database_url,
                database_ssl_mode=database_settings.database_ssl_mode,
                development_actor_user_id=operator.id,
                web_origin=ORIGIN,
                customer_mfa_encryption_key=Fernet.generate_key().decode(),
            )
            access = CustomerAccessService(
                sessions,
                settings.model_copy(update={"customer_passkeys_enabled": True}),
            )
            challenge = access.signup(
                SignupInput(
                    email="fictional-passkey@example.test",
                    password="fictional passkey password",
                    full_name="Fictional Customer",
                )
            )
            setup = access.mfa.setup(challenge.challenge_token)
            login = access.mfa.verify(
                challenge.challenge_token,
                hotp(setup.secret, int(datetime.now(UTC).timestamp() // 30) - 1),
            )
            yield PasskeyHarness(
                access,
                CustomerPasskeyService(access),
                login.session_token,
                setup.secret,
                ec.generate_private_key(ec.SECP256R1()),
                uuid4().bytes,
            )
        finally:
            transaction.rollback()


def test_signed_passkey_continues_to_mfa_without_issuing_a_full_session(
    passkeys: PasskeyHarness,
) -> None:
    passkeys.register()
    start = passkeys.service.options("LOGIN", None)
    result = passkeys.service.login(
        start["ceremony_token"], passkeys.assertion(start["options"])
    )
    assert result.mfa_required and result.next_action == "verify"
    with passkeys.access.sessions() as session:
        assert (
            session.scalar(select(func.count()).select_from(CustomerLoginSession)) == 1
        )
    with pytest.raises(ApiError):
        passkeys.access.identity(result.challenge_token)
    verified = passkeys.access.mfa.verify(
        result.challenge_token,
        hotp(passkeys.secret, int(datetime.now(UTC).timestamp() // 30)),
    )
    assert passkeys.access.identity(verified.session_token)


@pytest.mark.parametrize(
    "override",
    [
        {"origin": "https://other.example.test"},
        {"rp_id": "other.example.test"},
        {"flags": 1},
        {"flags": 4},
    ],
)
def test_signed_assertion_rejects_wrong_origin_rp_or_missing_presence_and_verification(
    passkeys: PasskeyHarness, override: dict
) -> None:
    passkeys.register()
    start = passkeys.service.options("LOGIN", None)
    credential = passkeys.assertion(start["options"], **override)
    with pytest.raises(ApiError):
        passkeys.service.login(start["ceremony_token"], credential)
    with pytest.raises(ApiError):
        passkeys.service.login(
            start["ceremony_token"], passkeys.assertion(start["options"])
        )


def test_ceremony_is_bound_to_browser_challenge_and_cannot_be_replayed(
    passkeys: PasskeyHarness,
) -> None:
    passkeys.register()
    first = passkeys.service.options("LOGIN", None)
    second = passkeys.service.options("LOGIN", None)
    with pytest.raises(ApiError):
        passkeys.service.login(
            second["ceremony_token"], passkeys.assertion(first["options"])
        )
    credential = passkeys.assertion(first["options"])
    passkeys.service.login(first["ceremony_token"], credential)
    with pytest.raises(ApiError):
        passkeys.service.login(first["ceremony_token"], credential)


def test_registration_rejects_missing_or_revoked_sessions(
    passkeys: PasskeyHarness,
) -> None:
    with pytest.raises(ApiError):
        passkeys.service.options("REGISTER", None)
    start = passkeys.service.options("REGISTER", passkeys.token)
    credential = passkeys.registration(start["options"])
    passkeys.access.logout(passkeys.token)
    with pytest.raises(ApiError):
        passkeys.service.register(passkeys.token, start["ceremony_token"], credential)
    with passkeys.access.sessions() as session:
        assert session.scalar(select(func.count()).select_from(CustomerPasskey)) == 0


def test_expired_ceremonies_cannot_be_used(passkeys: PasskeyHarness) -> None:
    passkeys.register()
    start = passkeys.service.options("LOGIN", None)
    with passkeys.access.sessions() as session, session.begin():
        row = session.get(
            CustomerPasskeyChallenge,
            hashlib.sha256(start["ceremony_token"].encode()).hexdigest(),
        )
        assert row is not None
        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    with pytest.raises(ApiError):
        passkeys.service.login(
            start["ceremony_token"], passkeys.assertion(start["options"])
        )


def test_recovery_invalidated_passkeys_cannot_sign_in(passkeys: PasskeyHarness) -> None:
    passkeys.register()
    start = passkeys.service.options("LOGIN", None)
    with passkeys.access.sessions() as session, session.begin():
        row = session.scalar(select(CustomerPasskey))
        assert row is not None
        factor = session.get(CustomerMfaFactor, row.account_id)
        assert factor is not None
        factor.version += 1
    with pytest.raises(ApiError):
        passkeys.service.login(
            start["ceremony_token"], passkeys.assertion(start["options"])
        )


def test_assertion_must_belong_to_the_registered_account(
    passkeys: PasskeyHarness,
) -> None:
    passkeys.register()
    start = passkeys.service.options("LOGIN", None)
    credential = passkeys.assertion(start["options"])
    credential["response"]["userHandle"] = bytes_to_base64url(uuid4().bytes)
    with pytest.raises(ApiError):
        passkeys.service.login(start["ceremony_token"], credential)


def test_removed_passkeys_cannot_sign_in(passkeys: PasskeyHarness) -> None:
    passkeys.register()
    key = passkeys.service.list(passkeys.token)["passkeys"][0]
    passkeys.service.remove(passkeys.token, UUID(key["id"]))
    start = passkeys.service.options("LOGIN", None)
    with pytest.raises(ApiError):
        passkeys.service.login(
            start["ceremony_token"], passkeys.assertion(start["options"])
        )


def test_another_account_cannot_register_against_or_remove_the_first_accounts_key(
    passkeys: PasskeyHarness,
) -> None:
    passkeys.register()
    key = passkeys.service.list(passkeys.token)["passkeys"][0]
    start = passkeys.service.options("REGISTER", passkeys.token)
    registration = passkeys.registration(start["options"])
    challenge = passkeys.access.signup(
        SignupInput(
            email="fictional-other-passkey@example.test",
            password="fictional second passkey password",
            full_name="Fictional Other Customer",
        )
    )
    setup = passkeys.access.mfa.setup(challenge.challenge_token)
    other = passkeys.access.mfa.verify(
        challenge.challenge_token,
        hotp(setup.secret, int(datetime.now(UTC).timestamp() // 30)),
    )
    assert passkeys.service.list(other.session_token)["passkeys"] == []
    with pytest.raises(ApiError):
        passkeys.service.register(
            other.session_token, start["ceremony_token"], registration
        )
    passkeys.service.remove(other.session_token, UUID(key["id"]))
    assert len(passkeys.service.list(passkeys.token)["passkeys"]) == 1


def test_old_mfa_proof_cannot_start_or_finish_registration(
    passkeys: PasskeyHarness,
) -> None:
    start = passkeys.service.options("REGISTER", passkeys.token)
    registration = passkeys.registration(start["options"])
    with passkeys.access.sessions() as session, session.begin():
        login = session.scalar(select(CustomerLoginSession))
        assert login is not None
        login.mfa_verified_at = datetime.now(UTC) - timedelta(minutes=11)
    with pytest.raises(ApiError):
        passkeys.service.options("REGISTER", passkeys.token)
    with pytest.raises(ApiError):
        passkeys.service.register(passkeys.token, start["ceremony_token"], registration)


def test_signature_and_counter_are_verified(passkeys: PasskeyHarness) -> None:
    passkeys.register()
    start = passkeys.service.options("LOGIN", None)
    credential = passkeys.assertion(start["options"])
    signature = bytearray(base64url_to_bytes(credential["response"]["signature"]))
    signature[-1] ^= 1
    credential["response"]["signature"] = bytes_to_base64url(bytes(signature))
    with pytest.raises(ApiError):
        passkeys.service.login(start["ceremony_token"], credential)
    start = passkeys.service.options("LOGIN", None)
    passkeys.service.login(
        start["ceremony_token"], passkeys.assertion(start["options"])
    )
    start = passkeys.service.options("LOGIN", None)
    with pytest.raises(ApiError):
        passkeys.service.login(
            start["ceremony_token"], passkeys.assertion(start["options"])
        )
