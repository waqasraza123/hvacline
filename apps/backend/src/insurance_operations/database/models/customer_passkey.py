from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from insurance_operations.database.models.base import Base, UuidPrimaryKeyMixin


class CustomerPasskey(UuidPrimaryKeyMixin, Base):
    __tablename__ = "customer_passkeys"
    __table_args__ = (
        ForeignKeyConstraint(
            ["agency_id", "account_id"],
            ["customer_accounts.agency_id", "customer_accounts.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("sign_count >= 0", name="counter_valid"),
        CheckConstraint("factor_version > 0", name="version_valid"),
    )

    agency_id: Mapped[UUID] = mapped_column(
        ForeignKey("agencies.id", ondelete="RESTRICT"), nullable=False
    )
    account_id: Mapped[UUID] = mapped_column(nullable=False, index=True)
    credential_id: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    public_key: Mapped[str] = mapped_column(Text, nullable=False)
    sign_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    factor_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class CustomerPasskeyChallenge(Base):
    __tablename__ = "customer_passkey_challenges"
    __table_args__ = (
        CheckConstraint("purpose IN ('REGISTER', 'LOGIN')", name="purpose_valid"),
        CheckConstraint(
            "(purpose = 'REGISTER') = (login_session_id IS NOT NULL)",
            name="session_valid",
        ),
    )

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    agency_id: Mapped[UUID] = mapped_column(
        ForeignKey("agencies.id", ondelete="RESTRICT"), nullable=False
    )
    login_session_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("customer_login_sessions.id", ondelete="RESTRICT")
    )
    purpose: Mapped[str] = mapped_column(Text, nullable=False)
    challenge: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
