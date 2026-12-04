import re
import secrets
from collections.abc import Callable
from functools import wraps
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session, sessionmaker

from insurance_operations.google_trial.provider import GoogleTrialError
from insurance_operations.google_trial.schemas import (
    AvailabilityInput,
    BookingInput,
    CallbackInput,
)
from insurance_operations.google_trial.security import failure
from insurance_operations.google_trial.service import GoogleTrialService
from insurance_operations.job_execution import JobDeadlineExceeded
from insurance_operations.settings import ApiSettings


def provider_errors[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return function(*args, **kwargs)
        except GoogleTrialError as error:
            raise failure(
                error.code,
                "Google Calendar could not complete this step. Check the connection "
                "and permissions, then refresh status.",
                503 if error.code in {"PROVIDER_UNAVAILABLE", "RATE_LIMITED"} else 409,
            ) from None
        except JobDeadlineExceeded:
            raise failure(
                "TIMEOUT",
                "The connection was interrupted. Check booking status before trying again.",
                503,
            ) from None

    return wrapped


def create_google_trial_router(
    settings: ApiSettings,
    sessions: sessionmaker[Session],
    service: GoogleTrialService | None = None,
) -> APIRouter:
    trial = service or GoogleTrialService(sessions, settings)
    router = APIRouter(prefix="/api/v1/google-trial")

    def visitor(
        response: Response,
        key: Annotated[str | None, Header(alias="X-Google-Trial-Key")] = None,
        token: Annotated[str | None, Header(alias="X-Google-Trial-Visitor")] = None,
    ) -> str:
        response.headers["Cache-Control"] = "no-store"
        secret = settings.google_trial_portal_secret
        if not settings.google_trial_enabled:
            raise failure(
                "DISABLED",
                "The Google Calendar booking demo is not available yet.",
                404,
            )
        if (
            secret is None
            or key is None
            or not secrets.compare_digest(
                secret.get_secret_value().encode(), key.encode()
            )
            or token is None
            or re.fullmatch(r"[A-Za-z0-9_-]{43}", token) is None
        ):
            raise failure(
                "UNAUTHORIZED",
                "Please use the Google Calendar demo on this website.",
                401,
            )
        return token

    Visitor = Annotated[str, Depends(visitor)]

    @router.post("/session")
    @provider_errors
    def start(token: Visitor) -> dict[str, object]:
        return trial.start(token)

    @router.get("/status")
    @provider_errors
    def status(token: Visitor) -> dict[str, object]:
        return trial.status(token)

    @router.post("/authorize")
    @provider_errors
    def authorize(token: Visitor) -> dict[str, object]:
        return trial.authorize(token)

    @router.post("/callback")
    @provider_errors
    def callback(data: CallbackInput, token: Visitor) -> dict[str, object]:
        return trial.callback(token, data)

    @router.get("/calendars")
    @provider_errors
    def calendars(token: Visitor) -> dict[str, object]:
        return trial.calendars(token)

    @router.post("/availability")
    @provider_errors
    def availability(data: AvailabilityInput, token: Visitor) -> dict[str, object]:
        return trial.availability(token, data)

    @router.post("/booking")
    @provider_errors
    def booking(data: BookingInput, token: Visitor) -> dict[str, object]:
        return trial.confirm(token, data)

    @router.post("/booking/status")
    @provider_errors
    def reconcile(token: Visitor) -> dict[str, object]:
        return trial.reconcile(token)

    @router.post("/disconnect")
    @provider_errors
    def disconnect(token: Visitor) -> dict[str, object]:
        return trial.disconnect(token)

    @router.post("/completed")
    @provider_errors
    def complete(token: Visitor) -> dict[str, object]:
        return trial.complete(token)

    return router
