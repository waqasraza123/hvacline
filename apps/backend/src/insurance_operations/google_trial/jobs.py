from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from insurance_operations.database.models.google_trial import (
    GoogleTrialBooking,
    GoogleTrialDaily,
    GoogleTrialSession,
)
from insurance_operations.settings import DatabaseSettings


def purge_trials(sessions: sessionmaker[Session], limit: int) -> None:
    now = datetime.now(UTC)
    with sessions() as session, session.begin():
        expired = list(
            session.scalars(
                select(GoogleTrialSession.id)
                .where(
                    (GoogleTrialSession.expires_at <= now)
                    | (GoogleTrialSession.credential_expires_at <= now),
                    (
                        GoogleTrialSession.credential.is_not(None)
                        | GoogleTrialSession.oauth_state_hash.is_not(None)
                        | GoogleTrialSession.oauth_verifier.is_not(None)
                    ),
                )
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        if expired:
            session.execute(
                update(GoogleTrialSession)
                .where(GoogleTrialSession.id.in_(expired))
                .values(credential=None, oauth_state_hash=None, oauth_verifier=None)
            )
        old = list(
            session.scalars(
                select(GoogleTrialSession.id)
                .where(
                    GoogleTrialSession.expires_at <= now - timedelta(days=7),
                )
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        if old:
            session.execute(
                delete(GoogleTrialBooking).where(GoogleTrialBooking.session_id.in_(old))
            )
            session.execute(
                delete(GoogleTrialSession).where(GoogleTrialSession.id.in_(old))
            )
        session.execute(
            delete(GoogleTrialDaily).where(
                GoogleTrialDaily.day < (now - timedelta(days=90)).date()
            )
        )


def collect_trial_jobs(
    sessions: sessionmaker[Session], limit: int
) -> list[Callable[[], None]]:
    with sessions() as session:
        settings = session.info.get("integration_settings")
        if (
            not isinstance(settings, DatabaseSettings)
            or not settings.google_trial_enabled
        ):
            return []
    return [partial(purge_trials, sessions, limit)]
