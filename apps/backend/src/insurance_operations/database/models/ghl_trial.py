from datetime import date, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from insurance_operations.database.models.base import Base


class GhlTrialSession(Base):
    __tablename__ = "ghl_trial_sessions"
    __table_args__ = (
        CheckConstraint(
            "state IN ('READY', 'AUTHORIZING', 'CHOOSE_LOCATION', "
            "'CONNECTED', 'BOOKED', 'DISCONNECTED')",
            name="state_valid",
        ),
        CheckConstraint("length(token_hash) = 64", name="digest_valid"),
        CheckConstraint("expires_at > created_at", name="expiry_valid"),
        Index("ix_ghl_trial_sessions_expiry", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    oauth_state_hash: Mapped[str | None] = mapped_column(Text)
    oauth_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    credential: Mapped[str | None] = mapped_column(Text)
    credential_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    company_id: Mapped[str | None] = mapped_column(Text)
    location_id: Mapped[str | None] = mapped_column(Text)
    location_name: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str | None] = mapped_column(Text)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    requests: Mapped[int] = mapped_column(Integer, nullable=False)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GhlTrialBooking(Base):
    __tablename__ = "ghl_trial_bookings"
    __table_args__ = (
        CheckConstraint(
            "state IN ('PREPARING', 'CONTACT_CREATING', 'CONTACT_UNKNOWN', "
            "'APPOINTMENT_CREATING', 'UNKNOWN', 'FAILED', 'CONFIRMED')",
            name="state_valid",
        ),
        CheckConstraint("ends_at > starts_at", name="time_valid"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("ghl_trial_sessions.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    request_id: Mapped[UUID] = mapped_column(nullable=False)
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    calendar_id: Mapped[str] = mapped_column(Text, nullable=False)
    calendar_name: Mapped[str] = mapped_column(Text, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    contact_id: Mapped[str | None] = mapped_column(Text)
    appointment_id: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class GhlTrialDaily(Base):
    __tablename__ = "ghl_trial_daily"
    __table_args__ = (
        CheckConstraint(
            "started >= 0 AND connected >= 0 AND booked >= 0 AND completed >= 0",
            name="counts_valid",
        ),
    )

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    started: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    connected: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    booked: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    completed: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
