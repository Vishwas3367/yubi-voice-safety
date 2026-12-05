from collections.abc import AsyncGenerator

import anyio
from sqlalchemy.orm import Session

from voice_safety.database.session import get_session_factory


async def db_session() -> AsyncGenerator[Session, None]:
    """Yield a lazy Session without pinning an AnyIO worker thread across FastAPI solve_dependencies."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(db.close)
