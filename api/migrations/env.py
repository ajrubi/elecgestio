# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Alembic environment.

Uses the same DB_* variables as the API. Migrations should run with a DDL user
(e.g. elecgestio_ddl); the API runs with a user without DDL rights (elecgestio_api).
"""

from alembic import context
from sqlalchemy import create_engine

from elecgestio_api.config import Settings

settings = Settings()


def run_migrations_offline() -> None:
    context.configure(url=settings.database_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(settings.database_url(), connect_args=settings.connect_args())
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
