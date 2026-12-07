"""Database connection of the core service (SQLAlchemy 2 + psycopg, PostgreSQL)."""

import functools
from collections.abc import Callable, Iterator
from datetime import datetime
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from psycopg import errors as pg_errors
from sqlalchemy import DateTime, Engine, create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session

from core.config import get_settings


class Base(DeclarativeBase):
    """Base class of every table of core_db.

    Every datetime column is "timestamptz": stored in UTC (docs/09).
    """

    type_annotation_map = {datetime: DateTime(timezone=True)}


@lru_cache
def get_engine() -> Engine:
    """Create the connection pool once and reuse it for the whole process.

    pool_pre_ping discards dead connections (e.g. after a database restart).
    connect_timeout stops a request from hanging when the database is down.
    hide_parameters keeps query values (personal data) out of error messages
    and therefore out of the logs (docs/06 D1.7).
    """
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )


def get_session(engine: Annotated[Engine, Depends(get_engine)]) -> Iterator[Session]:
    """Give each request its own session; services open the transaction (docs/06 D1.11)."""
    with Session(engine, expire_on_commit=False) as session:
        yield session


def retry_once_on_deadlock[**P, R](operation: Callable[P, R]) -> Callable[P, R]:
    """Run the operation again once if PostgreSQL broke a deadlock (error 40P01, rule 11).

    The operation must receive the Session as its first argument and open its
    own transaction, so running it again starts from a clean state.
    """

    @functools.wraps(operation)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return operation(*args, **kwargs)
        except OperationalError as error:
            if not isinstance(error.orig, pg_errors.DeadlockDetected):
                raise
            session = args[0]
            session.rollback()
            return operation(*args, **kwargs)

    return wrapper
