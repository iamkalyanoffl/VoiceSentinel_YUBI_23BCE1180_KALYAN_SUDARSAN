import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
URL = os.getenv("DATABASE_URL", "sqlite:///./voicesentinel.db")
engine = create_engine(URL, connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {}, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
class Base(DeclarativeBase): pass

def upgrade_schema():
    """Apply small additive migrations for existing local/demo databases."""
    inspector = inspect(engine)
    if "findings" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("findings")}
    with engine.begin() as connection:
        if "source" not in columns:
            connection.execute(text(
                "ALTER TABLE findings ADD COLUMN source VARCHAR(30) NOT NULL DEFAULT 'deterministic'"
            ))
        if "confidence" not in columns:
            connection.execute(text("ALTER TABLE findings ADD COLUMN confidence FLOAT"))
def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()
