import os

os.environ["USE_PG_VECTOR"] = "0"
os.environ.pop("OPENAI_API_KEY", None)

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import db, models, rag

db.engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
db.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=db.engine)

from backend.app.main import app


@pytest.fixture(scope="function")
def test_db():
    models.Base.metadata.drop_all(bind=db.engine)
    models.Base.metadata.create_all(bind=db.engine)

    def override_get_db():
        database = db.SessionLocal()
        try:
            yield database
        finally:
            database.close()

    app.dependency_overrides[db.get_db] = override_get_db
    yield db.SessionLocal
    app.dependency_overrides.clear()
    models.Base.metadata.drop_all(bind=db.engine)


@pytest.fixture
def client(test_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def test_user_data():
    return {
        "email": "testuser@example.com",
        "password": "TestPassword123",
    }


@pytest.fixture
def auth_headers(client, test_user_data):
    response = client.post("/signup", json=test_user_data)
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def reset_rag_index():
    rag._index = None
    rag._id_map = []
    yield
    rag._index = None
    rag._id_map = []


@pytest.fixture(autouse=True)
def mock_embeddings(monkeypatch):
    def fake_embed_texts(texts):
        return np.array(
            [[float(i) / max(len(texts), 1)] * 384 for i in range(len(texts))],
            dtype=np.float32,
        )

    def fake_embed_single(text):
        return np.array([0.1] * 384, dtype=np.float32)

    monkeypatch.setattr("backend.app.rag.embed_texts", fake_embed_texts)
    monkeypatch.setattr("backend.app.rag.embed_single", fake_embed_single)


@pytest.fixture(autouse=True)
def mock_cache(monkeypatch):
    store = {}

    def fake_get_cached(key):
        return store.get(key)

    def fake_set_cached(key, value, ttl=300):
        store[key] = value

    monkeypatch.setattr("backend.app.cache.get_cached", fake_get_cached)
    monkeypatch.setattr("backend.app.cache.set_cached", fake_set_cached)
    monkeypatch.setattr("backend.app.main.cache.get_cached", fake_get_cached)
    monkeypatch.setattr("backend.app.main.cache.set_cached", fake_set_cached)
    return store
