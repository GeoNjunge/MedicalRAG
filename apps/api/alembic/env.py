"""Alembic migration environment."""

from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1]
ML_CORE_SRC = REPO_ROOT / "ml_core" / "src"

sys.path.insert(0, str(API_ROOT))
sys.path.insert(0, str(ML_CORE_SRC))

from app.core.config import config  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import normalize_database_url  # noqa: E402
from app.models.job import Job  # noqa: E402,F401
from app.models.job_event_outbox import JobEventOutbox  # noqa: E402,F401

config_file = context.config

if config_file.config_file_name is not None:
    fileConfig(config_file.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    return normalize_database_url(config.DATABASE_URL)


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config_file.get_section(config_file.config_ini_section) or {}
    configuration["sqlalchemy.url"] = get_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
