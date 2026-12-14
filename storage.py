"""One database per process. Never send the connection string to the browser."""
import logging
import os
from pathlib import Path

import streamlit as st
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from streamlit.errors import StreamlitSecretNotFoundError


def database_url():
    try:
        secret = st.secrets.get("DATABASE_URL")
    except StreamlitSecretNotFoundError:
        secret = None
    value = (secret or os.getenv("DATABASE_URL") or "").strip()
    return "postgresql://" + value[11:] if value.startswith("postgres://") else value


def connect(metadata, filename, seed=None):
    url = database_url()
    local = f"sqlite:///{Path(__file__).with_name(filename)}"
    for target in ([url, local] if url else [local]):
        engine = None
        try:
            parsed = make_url(target)
            if parsed.get_backend_name() == "postgresql":
                parsed = parsed.set(drivername="postgresql+psycopg2")
                host = parsed.query.get("host", parsed.host)
                if host and host not in ("localhost", "127.0.0.1", "::1") and not str(host).startswith("/"):
                    if "sslmode" not in parsed.query:
                        parsed = parsed.update_query_dict({"sslmode": "require"})
                if "connect_timeout" not in parsed.query:
                    parsed = parsed.update_query_dict({"connect_timeout": "6"})
            engine = create_engine(parsed, pool_pre_ping=True, hide_parameters=True)
            with engine.begin() as conn:
                if engine.dialect.name == "postgresql":
                    conn.exec_driver_sql("SELECT pg_advisory_xact_lock(71234002)")
                metadata.create_all(conn)
                if seed:
                    seed(conn)
            return engine
        except (SQLAlchemyError, ValueError, ImportError) as exc:
            if engine is not None:
                engine.dispose()
            logging.warning("Storage startup failed (%s), using fallback", type(exc).__name__)
    return None
