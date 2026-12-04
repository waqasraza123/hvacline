"""Isolated temporary visitor OAuth and test appointments."""

import sqlalchemy as sa
from alembic import op

revision = "20261204_0034"
down_revision = "20261203_0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "google_trial_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("token_hash", sa.Text(), unique=True, nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("oauth_state_hash", sa.Text()),
        sa.Column("oauth_expires_at", sa.DateTime(timezone=True)),
        sa.Column("credential", sa.Text()),
        sa.Column("credential_expires_at", sa.DateTime(timezone=True)),
        sa.Column("oauth_verifier", sa.Text()),
        sa.Column("connected_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requests", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "state IN ('READY', 'AUTHORIZING', 'CONNECTED', 'BOOKED', 'DISCONNECTED')",
            name="state_valid",
        ),
        sa.CheckConstraint("length(token_hash) = 64", name="digest_valid"),
        sa.CheckConstraint("expires_at > created_at", name="expiry_valid"),
    )
    op.create_index(
        "ix_google_trial_sessions_expiry", "google_trial_sessions", ["expires_at"]
    )
    op.create_table(
        "google_trial_bookings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("google_trial_sessions.id", ondelete="RESTRICT"),
            unique=True,
            nullable=False,
        ),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("calendar_id", sa.Text(), nullable=False),
        sa.Column("calendar_name", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("event_id", sa.Text(), unique=True, nullable=False),
        sa.Column("error_code", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "state IN ('CREATING', 'UNKNOWN', 'CONFIRMED')",
            name="state_valid",
        ),
        sa.CheckConstraint("ends_at > starts_at", name="time_valid"),
    )
    op.create_table(
        "google_trial_daily",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("started", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("connected", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("booked", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint(
            "started >= 0 AND connected >= 0 AND booked >= 0 AND completed >= 0",
            name="counts_valid",
        ),
    )


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM google_trial_sessions) THEN "
        "RAISE EXCEPTION 'Retain Google Calendar trial history; disable and drain trials "
        "before downgrade'; END IF; END $$"
    )
    op.drop_table("google_trial_bookings")
    op.drop_table("google_trial_sessions")
    op.drop_table("google_trial_daily")
