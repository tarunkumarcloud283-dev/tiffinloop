"""A small connection pool to Cloud SQL for PostgreSQL, over its private IP."""
import os
import ssl
import threading

import sqlalchemy

_engine = None
_engine_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id UUID PRIMARY KEY,
    customer_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    office TEXT NOT NULL,
    dish TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 20),
    amount INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'placed',
    payment_ref TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


def engine():
    """Create the pool on first use, and the orders table if it doesn't exist yet."""
    global _engine
    with _engine_lock:
        if _engine is None:
            # Cloud SQL accepts only encrypted connections. The traffic stays on the
            # private network, so this lab skips checking the server certificate.
            tls = ssl.create_default_context()
            tls.check_hostname = False
            tls.verify_mode = ssl.CERT_NONE
            url = sqlalchemy.engine.URL.create(
                drivername="postgresql+pg8000",
                username=os.environ["DB_USER"],
                password=os.environ["DB_PASS"],
                host=os.environ["DB_HOST"],
                port=5432,
                database=os.environ.get("DB_NAME", "tiffin"),
            )
            new_engine = sqlalchemy.create_engine(
                url,
                connect_args={"ssl_context": tls, "timeout": 10},
                pool_size=2,
                max_overflow=2,
                pool_timeout=30,
                pool_recycle=1800,
                pool_pre_ping=True,
            )
            with new_engine.begin() as conn:
                conn.execute(sqlalchemy.text(SCHEMA))
            _engine = new_engine
    return _engine
