import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./data/dev.db")

if DATABASE_URL.startswith("sqlite:///") and os.path.dirname(DATABASE_URL[len("sqlite:///"):]):
    os.makedirs(os.path.dirname(DATABASE_URL[len("sqlite:///"):]), exist_ok=True)

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def add_missing_columns():
    """create_all() never alters existing tables, so add columns introduced after a database was made."""
    with engine.begin() as conn:
        columns = {column["name"] for column in inspect(conn).get_columns("document_chunks")}
        if "page" not in columns:
            conn.execute(text("ALTER TABLE document_chunks ADD COLUMN page INTEGER"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
