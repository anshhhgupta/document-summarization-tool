"""
Run this once to create all tables:
    python -m app.db.init_db
"""
import os

from app.db.base import Base
from app.db.models import *  # noqa: F401, F403 — registers all models with Base
from app.db.session import engine


def init_db() -> None:
    os.makedirs("./data", exist_ok=True)
    Base.metadata.create_all(bind=engine)
    print("Database tables created.")


if __name__ == "__main__":
    init_db()
