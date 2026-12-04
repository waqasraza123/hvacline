from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from insurance_operations.database.connection import create_database_engine
from insurance_operations.settings import DatabaseSettings, RuntimeEnvironment

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def clear_disposable_conversations(database_engine: Engine) -> None:
    with database_engine.begin() as connection:
        if inspect(connection).has_table("google_trial_sessions"):
            connection.execute(text("TRUNCATE TABLE google_trial_bookings, google_trial_sessions, google_trial_daily"))
        if inspect(connection).has_table("customer_passkeys"):
            connection.execute(text("TRUNCATE TABLE customer_passkey_challenges, customer_passkeys"))
        if inspect(connection).has_table("ghl_trial_sessions"):
            connection.execute(text("TRUNCATE TABLE ghl_trial_bookings, ghl_trial_sessions, ghl_trial_daily"))
        if inspect(connection).has_table("customer_phone_access"):
            connection.execute(text("TRUNCATE TABLE customer_phone_access"))
        if inspect(connection).has_table("workspace_businesses"):
            connection.execute(text("TRUNCATE TABLE workspace_sessions, workspace_invitations, workspace_credentials, workspace_businesses, workspace_login_limits"))
        if inspect(connection).has_table("staff_alerts"):
            connection.execute(text("TRUNCATE TABLE staff_alerts"))
        if inspect(connection).has_table("lead_recovery_cases"):
            connection.execute(text("TRUNCATE TABLE lead_recovery_cases CASCADE"))
        if inspect(connection).has_table("conversation_sessions"):
            connection.execute(text("TRUNCATE TABLE conversation_sessions CASCADE"))


@pytest.fixture(scope="session")
def database_settings() -> DatabaseSettings:
    settings = DatabaseSettings()
    if settings.app_environment is not RuntimeEnvironment.TEST:
        pytest.fail("database tests require APP_ENVIRONMENT=test")
    return settings


@pytest.fixture(scope="session")
def migrated_database(database_settings: DatabaseSettings) -> Iterator[Engine]:
    alembic_config = Config(str(REPOSITORY_ROOT / "alembic.ini"))
    database_engine = create_database_engine(
        database_settings,
        service_name="migration-tests",
    )
    try:
        clear_disposable_conversations(database_engine)
        command.downgrade(alembic_config, "base")
        command.upgrade(alembic_config, "head")
        yield database_engine
    finally:
        try:
            clear_disposable_conversations(database_engine)
            command.downgrade(alembic_config, "base")
        finally:
            database_engine.dispose()
