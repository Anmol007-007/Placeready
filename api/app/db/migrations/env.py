from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

from app.config import settings
from app.db.base import Base
import app.db.models  # noqa: F401  (importing this registers every table with Base)

config = context.config

# Use the database address from our settings, not from alembic.ini.
config.set_main_option("sqlalchemy.url", settings.database_url)

# Set up logging as described in alembic.ini.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Alembic compares this list of tables with the real database to write migrations.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    # Writes SQL without connecting to the database. We won't use this yet.
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Connects to the database and applies the migrations.
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()