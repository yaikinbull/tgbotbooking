from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, Engine
from sqlalchemy.engine import make_url


def connect(url: str) -> Engine:
    address = make_url(url)
    if address.get_backend_name() != "postgresql":
        raise ValueError("Expected a PostgreSQL URL")
    return create_engine(address.set(drivername="postgresql+psycopg"),
                         hide_parameters=True, pool_pre_ping=True,
                         connect_args={"connect_timeout": 10})


def migrate(engine: Engine):
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
