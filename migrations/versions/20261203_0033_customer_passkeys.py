"""Customer passkeys and single-use browser-bound ceremonies."""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0033"
down_revision = "20261201_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "customer_passkeys",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "agency_id",
            sa.Uuid(),
            sa.ForeignKey("agencies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.Text(), unique=True, nullable=False),
        sa.Column("public_key", sa.Text(), nullable=False),
        sa.Column("sign_count", sa.BigInteger(), nullable=False),
        sa.Column("factor_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["agency_id", "account_id"],
            ["customer_accounts.agency_id", "customer_accounts.id"],
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("sign_count >= 0", name="counter_valid"),
        sa.CheckConstraint("factor_version > 0", name="version_valid"),
    )
    op.create_index(
        "ix_customer_passkeys_account_id", "customer_passkeys", ["account_id"]
    )
    op.create_table(
        "customer_passkey_challenges",
        sa.Column("token_hash", sa.Text(), primary_key=True),
        sa.Column(
            "agency_id",
            sa.Uuid(),
            sa.ForeignKey("agencies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "login_session_id",
            sa.Uuid(),
            sa.ForeignKey("customer_login_sessions.id", ondelete="RESTRICT"),
        ),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("challenge", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("purpose IN ('REGISTER', 'LOGIN')", name="purpose_valid"),
        sa.CheckConstraint(
            "(purpose = 'REGISTER') = (login_session_id IS NOT NULL)",
            name="session_valid",
        ),
    )
    op.create_index(
        "ix_customer_passkey_challenges_expires_at",
        "customer_passkey_challenges",
        ["expires_at"],
    )


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM customer_passkeys) THEN RAISE EXCEPTION 'Remove customer passkeys before downgrade'; END IF; END $$"
    )
    op.drop_table("customer_passkey_challenges")
    op.drop_table("customer_passkeys")
