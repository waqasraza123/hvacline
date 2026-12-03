from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from insurance_operations.customer_access.passkeys import (
    CustomerPasskeyService,
    PasskeyRemoveInput,
    PasskeyResponseInput,
)
from insurance_operations.customer_access.schemas import MfaChallengeResponse
from insurance_operations.customer_access.service import CustomerAccessService


def create_passkey_router(
    access: CustomerAccessService, portal: Callable[..., None]
) -> APIRouter:
    router = APIRouter(prefix="/auth/passkeys", dependencies=[Depends(portal)])
    service = CustomerPasskeyService(access)

    def token(authorization: str | None) -> str | None:
        return (
            authorization[7:]
            if authorization and authorization.startswith("Bearer ")
            else None
        )

    @router.get("/config")
    def configuration(response: Response) -> dict[str, bool]:
        response.headers["Cache-Control"] = "no-store"
        return {"enabled": access.settings.customer_passkeys_enabled}

    @router.get("/list")
    def list_keys(
        response: Response, authorization: Annotated[str | None, Header()] = None
    ) -> dict[str, object]:
        response.headers["Cache-Control"] = "no-store"
        return service.list(token(authorization))

    @router.post("/register-options")
    def register_options(
        response: Response, authorization: Annotated[str | None, Header()] = None
    ) -> dict[str, object]:
        response.headers["Cache-Control"] = "no-store"
        return service.options("REGISTER", token(authorization))

    @router.post("/login-options")
    def login_options(response: Response) -> dict[str, object]:
        response.headers["Cache-Control"] = "no-store"
        return service.options("LOGIN", None)

    @router.post("/register")
    def register(
        data: PasskeyResponseInput,
        response: Response,
        authorization: Annotated[str | None, Header()] = None,
        ceremony: Annotated[str | None, Header(alias="X-Passkey-Ceremony")] = None,
    ) -> dict[str, bool]:
        response.headers["Cache-Control"] = "no-store"
        return service.register(token(authorization), ceremony, data.credential)

    @router.post("/login", response_model=MfaChallengeResponse)
    def login(
        data: PasskeyResponseInput,
        response: Response,
        ceremony: Annotated[str | None, Header(alias="X-Passkey-Ceremony")] = None,
    ) -> MfaChallengeResponse:
        response.headers["Cache-Control"] = "no-store"
        return service.login(ceremony, data.credential)

    @router.post("/remove")
    def remove(
        data: PasskeyRemoveInput,
        response: Response,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict[str, bool]:
        response.headers["Cache-Control"] = "no-store"
        return service.remove(token(authorization), data.id)

    return router
