from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def session_factory(url, *, worker_timeout=None):
    options = {}
    if worker_timeout is not None:
        # Bound connection/pool/SQL waits so DB outages cannot strand worker shutdown.
        seconds = int(worker_timeout)
        options = {
            "pool_timeout": seconds,
            "connect_args": {
                "connect_timeout": seconds,
                "options": f"-c statement_timeout={seconds * 1000} -c lock_timeout=1000",
            },
        }
    return sessionmaker(
        create_engine(url, pool_pre_ping=True, hide_parameters=True, **options),
        expire_on_commit=False,
    )
