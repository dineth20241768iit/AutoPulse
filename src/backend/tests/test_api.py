import pytest
import seed_db
from app import create_app

@pytest.fixture()
def client(tmp_path):
    db_path = str(tmp_path / "test.db")
    seed_db.seed(db_path)
    app = create_app({"DATABASE": db_path, "TESTING": True})
    return app.test_client()

def test_health(client):
    assert client.get("/api/health").get_json() == {"status": "ok"}