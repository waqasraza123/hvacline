import re
import secrets
from collections.abc import Callable
from functools import wraps
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.orm import Session, sessionmaker

from insurance_operations.ghl.provider import GhlError
from insurance_operations.ghl_trial.schemas import (
    AvailabilityInput,
    BookingInput,
    CallbackInput,
    LocationInput,
)
from insurance_operations.ghl_trial.service import GhlTrialService, failure
from insurance_operations.job_execution import JobDeadlineExceeded
from insurance_operations.settings import ApiSettings


def provider_errors[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return function(*args, **kwargs)
        except GhlError as error:
            raise failure(
                error.code,
                "GoHighLevel could not complete this step. Check the connection "
                "and permissions, then refresh status.",
                503 if error.retryable else 409,
            ) from None
        except JobDeadlineExceeded:
            raise failure(
                "GHL_TRIAL_TIMEOUT",
                "The connection was interrupted. Check booking status before trying again.",
                503,
            ) from None

    return wrapped


def create_ghl_trial_router(
    settings: ApiSettings,
    sessions: sessionmaker[Session],
    service: GhlTrialService | None = None,
) -> APIRouter:
    trial = service or GhlTrialService(sessions, settings)
    router = APIRouter(prefix="/api/v1/ghl-trial")

    def visitor(
        response: Response,
        key: Annotated[str | None, Header(alias="X-GHL-Trial-Key")] = None,
        token: Annotated[str | None, Header(alias="X-GHL-Trial-Visitor")] = None,
    ) -> str:
        response.headers["Cache-Control"] = "no-store"
        secret = settings.ghl_trial_portal_secret
        if not settings.ghl_trial_enabled:
            raise failure(
                "GHL_TRIAL_DISABLED", "The GHL booking demo is not available yet.", 404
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
                "GHL_TRIAL_UNAUTHORIZED",
                "Please use the GHL demo on this website.",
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

    @router.get("/locations")
    @provider_errors
    def locations(
        token: Visitor, page: str | None = Query(default=None, max_length=4096)
    ) -> dict[str, object]:
        return trial.locations(token, page)

    @router.post("/location")
    @provider_errors
    def location(data: LocationInput, token: Visitor) -> dict[str, object]:
        return trial.choose_location(token, data.location_id)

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
