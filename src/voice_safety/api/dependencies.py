from collections.abc import Generator

from sqlalchemy.orm import Session

from voice_safety.database.session import get_session


def db_session() -> Generator[Session, None, None]:
    yield from get_session()
