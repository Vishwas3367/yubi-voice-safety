from voice_safety.database.models import *  # noqa: F403
from voice_safety.database.session import Base, get_engine, get_session_factory
from voice_safety.detection.policy_registry import seed_policies


def init_database() -> None:
    engine = get_engine()
    Base.metadata.create_all(engine)
    factory = get_session_factory()
    db = factory()
    try:
        seed_policies(db)
        db.commit()
    finally:
        db.close()
