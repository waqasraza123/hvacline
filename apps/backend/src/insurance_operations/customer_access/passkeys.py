import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorAttachment,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from insurance_operations.database.models.customer_account import CustomerAccount
from insurance_operations.database.models.customer_mfa import CustomerMfaFactor
from insurance_operations.database.models.customer_passkey import (
    CustomerPasskey,
    CustomerPasskeyChallenge,
)
from insurance_operations.database.models.identity import AppUser
from insurance_operations.errors import ApiError

if TYPE_CHECKING:
    from insurance_operations.customer_access.schemas import MfaChallengeResponse
    from insurance_operations.customer_access.service import CustomerAccessService

CEREMONY_SECONDS = 300


class PasskeyResponseInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    credential: dict[str, Any] = Field(repr=False)

    @field_validator("credential")
    @classmethod
    def bounded_credential(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value)) > 65_536:
            raise ValueError("Passkey response is too large")
        return value


class PasskeyRemoveInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    id: UUID


def rejected() -> ApiError:
    return ApiError(
        status_code=401,
        code="PASSKEY_REJECTED",
        message="Passkey sign-in could not be confirmed. Try again or use your password.",
    )


def credential_client_data(credential: dict[str, Any]) -> dict[str, Any]:
    try:
        response = credential["response"]
        if not isinstance(response, dict) or not isinstance(
            response.get("clientDataJSON"), str
        ):
            raise ValueError("Missing client data")
        value = json.loads(base64url_to_bytes(response["clientDataJSON"]))
        if (
            not isinstance(value, dict)
            or value.get("crossOrigin", False) is not False
            or "topOrigin" in value
        ):
            raise ValueError("Cross-origin passkeys are not supported")
        return value
    except (KeyError, TypeError, ValueError) as error:
        raise rejected() from error


class CustomerPasskeyService:
    def __init__(self, access: "CustomerAccessService") -> None:
        self.access = access

    def configuration(self) -> tuple[str, str]:
        origin = self.access.settings.web_origin
        parsed = urlsplit(origin)
        if not self.access.settings.customer_passkeys_enabled:
            raise ApiError(
                status_code=404,
                code="PASSKEYS_DISABLED",
                message="Passkey sign-in is not enabled. Use your password.",
            )
        if not parsed.hostname or (
            parsed.scheme != "https" and parsed.hostname != "localhost"
        ):
            raise ApiError(
                status_code=503,
                code="PASSKEYS_UNAVAILABLE",
                message="Passkey sign-in is not configured. Use your password.",
            )
        return parsed.hostname, origin

    def options(
        self, purpose: Literal["REGISTER", "LOGIN"], token: str | None
    ) -> dict[str, Any]:
        rp_id, _ = self.configuration()
        self.access._throttle(None)
        browser_token = secrets.token_urlsafe(32)
        with self.access.sessions() as session, session.begin():
            business = self.access._business(session)
            login_session_id: UUID | None = None
            if purpose == "REGISTER":
                _, profile, login_session = self.access.session_identity(session, token)
                if (
                    login_session.mfa_verified_at is None
                    or login_session.mfa_verified_at
                    < datetime.now(UTC) - timedelta(minutes=10)
                ):
                    raise ApiError(
                        status_code=403,
                        code="PASSKEY_REAUTH_REQUIRED",
                        message="Sign in with your authenticator again before adding a passkey.",
                    )
                account = session.get(CustomerAccount, profile.id)
                if account is None:
                    raise rejected()
                factor = self.access.mfa.factor(session, account)
                existing = session.scalars(
                    select(CustomerPasskey).where(
                        CustomerPasskey.account_id == account.id,
                        CustomerPasskey.factor_version == factor.version,
                    )
                ).all()
                if len(existing) >= 10:
                    raise ApiError(
                        status_code=409,
                        code="PASSKEY_LIMIT",
                        message="Remove a saved passkey before adding another.",
                    )
                registration_options = generate_registration_options(
                    rp_id=rp_id,
                    rp_name="HVACLine",
                    user_id=account.id.bytes,
                    user_name=profile.email,
                    user_display_name=profile.full_name,
                    timeout=60_000,
                    authenticator_selection=AuthenticatorSelectionCriteria(
                        authenticator_attachment=AuthenticatorAttachment.PLATFORM,
                        resident_key=ResidentKeyRequirement.REQUIRED,
                        user_verification=UserVerificationRequirement.REQUIRED,
                    ),
                    exclude_credentials=[
                        PublicKeyCredentialDescriptor(
                            id=base64url_to_bytes(item.credential_id)
                        )
                        for item in existing
                    ],
                )
                options_json = options_to_json(registration_options)
                challenge_bytes = registration_options.challenge
                login_session_id = login_session.id
            else:
                authentication_options = generate_authentication_options(
                    rp_id=rp_id,
                    timeout=60_000,
                    user_verification=UserVerificationRequirement.REQUIRED,
                )
                options_json = options_to_json(authentication_options)
                challenge_bytes = authentication_options.challenge
            session.execute(
                delete(CustomerPasskeyChallenge).where(
                    CustomerPasskeyChallenge.expires_at <= datetime.now(UTC)
                )
            )
            session.add(
                CustomerPasskeyChallenge(
                    token_hash=hashlib.sha256(browser_token.encode()).hexdigest(),
                    agency_id=business.agency_id,
                    login_session_id=login_session_id,
                    purpose=purpose,
                    challenge=bytes_to_base64url(challenge_bytes),
                    expires_at=datetime.now(UTC) + timedelta(seconds=CEREMONY_SECONDS),
                )
            )
            return {
                "options": json.loads(options_json),
                "ceremony_token": browser_token,
                "expires_in": CEREMONY_SECONDS,
            }

    def consume(
        self, browser_token: str | None, purpose: str
    ) -> tuple[UUID, UUID | None, bytes]:
        self.configuration()
        if not browser_token or len(browser_token) != 43:
            raise rejected()
        with self.access.sessions() as session, session.begin():
            row = session.execute(
                delete(CustomerPasskeyChallenge)
                .where(
                    CustomerPasskeyChallenge.token_hash
                    == hashlib.sha256(browser_token.encode()).hexdigest(),
                )
                .returning(
                    CustomerPasskeyChallenge.agency_id,
                    CustomerPasskeyChallenge.login_session_id,
                    CustomerPasskeyChallenge.challenge,
                    CustomerPasskeyChallenge.expires_at,
                    CustomerPasskeyChallenge.purpose,
                )
            ).one_or_none()
        if row is None or row.expires_at <= datetime.now(UTC) or row.purpose != purpose:
            raise rejected()
        return row.agency_id, row.login_session_id, base64url_to_bytes(row.challenge)

    def register(
        self, token: str | None, browser_token: str | None, credential: dict[str, Any]
    ) -> dict[str, bool]:
        rp_id, origin = self.configuration()
        agency_id, login_session_id, challenge = self.consume(browser_token, "REGISTER")
        credential_client_data(credential)
        try:
            verified = verify_registration_response(
                credential=credential,
                expected_challenge=challenge,
                expected_rp_id=rp_id,
                expected_origin=origin,
                require_user_verification=True,
            )
        except Exception as error:
            raise rejected() from error
        try:
            with self.access.sessions() as session, session.begin():
                actor, profile, login_session = self.access.session_identity(
                    session, token
                )
                if login_session.id != login_session_id or actor.agency_id != agency_id:
                    raise rejected()
                account = session.get(CustomerAccount, profile.id)
                if account is None:
                    raise rejected()
                factor = self.access.mfa.factor(session, account)
                self.access.session_identity(session, token)
                if (
                    login_session.mfa_verified_at is None
                    or login_session.mfa_verified_at
                    < datetime.now(UTC) - timedelta(minutes=10)
                ):
                    raise ApiError(
                        status_code=403,
                        code="PASSKEY_REAUTH_REQUIRED",
                        message="Sign in with your authenticator again before adding a passkey.",
                    )
                existing = session.scalars(
                    select(CustomerPasskey).where(
                        CustomerPasskey.account_id == account.id,
                        CustomerPasskey.factor_version == factor.version,
                    )
                ).all()
                if len(existing) >= 10:
                    raise ApiError(
                        status_code=409,
                        code="PASSKEY_LIMIT",
                        message="Remove a saved passkey before adding another.",
                    )
                session.add(
                    CustomerPasskey(
                        id=uuid4(),
                        agency_id=agency_id,
                        account_id=account.id,
                        credential_id=bytes_to_base64url(verified.credential_id),
                        public_key=bytes_to_base64url(verified.credential_public_key),
                        sign_count=verified.sign_count,
                        factor_version=factor.version,
                        created_at=datetime.now(UTC),
                    )
                )
        except IntegrityError as error:
            raise ApiError(
                status_code=409,
                code="PASSKEY_EXISTS",
                message="That passkey is already registered. Use a different passkey.",
            ) from error
        return {"registered": True}

    def login(
        self, browser_token: str | None, credential: dict[str, Any]
    ) -> "MfaChallengeResponse":
        rp_id, origin = self.configuration()
        agency_id, _, challenge = self.consume(browser_token, "LOGIN")
        credential_client_data(credential)
        credential_id = credential.get("id")
        if not isinstance(credential_id, str) or len(credential_id) > 2048:
            raise rejected()
        self.access._throttle(f"passkey:{credential_id}")
        with self.access.sessions() as session, session.begin():
            business = self.access._business(session)
            initial = session.scalar(
                select(CustomerPasskey).where(
                    CustomerPasskey.credential_id == credential_id,
                    CustomerPasskey.agency_id == business.agency_id,
                )
            )
            if initial is None or business.agency_id != agency_id:
                raise rejected()
            account = session.get(CustomerAccount, initial.account_id)
            user = session.get(AppUser, account.app_user_id) if account else None
            if (
                account is None
                or user is None
                or user.status != "ACTIVE"
                or user.disabled_at is not None
            ):
                raise rejected()
            factor = self.access.mfa.factor(session, account)
            key = session.scalar(
                select(CustomerPasskey)
                .where(CustomerPasskey.id == initial.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if (
                key is None
                or key.factor_version != factor.version
                or factor.enabled_at is None
            ):
                raise rejected()
            try:
                handle = credential["response"]["userHandle"]
                if (
                    not isinstance(handle, str)
                    or base64url_to_bytes(handle) != account.id.bytes
                ):
                    raise ValueError("Account handle mismatch")
                verified = verify_authentication_response(
                    credential=credential,
                    expected_challenge=challenge,
                    expected_rp_id=rp_id,
                    expected_origin=origin,
                    credential_public_key=base64url_to_bytes(key.public_key),
                    credential_current_sign_count=key.sign_count,
                    require_user_verification=True,
                )
            except Exception as error:
                raise rejected() from error
            key.sign_count = verified.new_sign_count
            return self.access.mfa.start(session, account)

    def list(self, token: str | None) -> dict[str, Any]:
        self.configuration()
        with self.access.sessions() as session:
            _, profile, _ = self.access.session_identity(session, token)
            account = session.get(CustomerAccount, profile.id)
            if account is None:
                raise rejected()
            factor = session.get(CustomerMfaFactor, account.id)
            rows = session.scalars(
                select(CustomerPasskey)
                .where(CustomerPasskey.account_id == profile.id)
                .order_by(CustomerPasskey.created_at)
            ).all()
            return {
                "passkeys": [
                    {
                        "id": str(row.id),
                        "created_at": row.created_at.isoformat(),
                        "active": factor is not None
                        and row.factor_version == factor.version,
                    }
                    for row in rows
                ]
            }

    def remove(self, token: str | None, key_id: UUID) -> dict[str, bool]:
        self.configuration()
        with self.access.sessions() as session, session.begin():
            _, profile, _ = self.access.session_identity(session, token)
            session.execute(
                delete(CustomerPasskey).where(
                    CustomerPasskey.id == key_id,
                    CustomerPasskey.account_id == profile.id,
                )
            )
        return {"removed": True}
