from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from insurance_operations.database.models.ghl_trial import (
    GhlTrialBooking,
    GhlTrialDaily,
    GhlTrialSession,
)
from insurance_operations.settings import DatabaseSettings


def purge_trials(sessions: sessionmaker[Session], limit: int) -> None:
    now = datetime.now(UTC)
    with sessions() as session, session.begin():
        expired = list(
            session.scalars(
                select(GhlTrialSession.id)
                .where(
                    GhlTrialSession.expires_at <= now,
                    (
                        GhlTrialSession.credential.is_not(None)
                        | GhlTrialSession.oauth_state_hash.is_not(None)
                    ),
                )
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        if expired:
            session.execute(
                update(GhlTrialSession)
                .where(GhlTrialSession.id.in_(expired))
                .values(credential=None, oauth_state_hash=None)
            )
        old = list(
            session.scalars(
                select(GhlTrialSession.id)
                .where(
                    GhlTrialSession.expires_at <= now - timedelta(days=7),
                )
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        if old:
            session.execute(
                delete(GhlTrialBooking).where(GhlTrialBooking.session_id.in_(old))
            )
            session.execute(delete(GhlTrialSession).where(GhlTrialSession.id.in_(old)))
        session.execute(
            delete(GhlTrialDaily).where(
                GhlTrialDaily.day < (now - timedelta(days=90)).date()
            )
        )


def collect_trial_jobs(
    sessions: sessionmaker[Session], limit: int
) -> list[Callable[[], None]]:
    with sessions() as session:
        settings = session.info.get("integration_settings")
        if not isinstance(settings, DatabaseSettings) or not settings.ghl_trial_enabled:
            return []
    return [partial(purge_trials, sessions, limit)]
