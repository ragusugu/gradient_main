"""Exercise the actual Media app factory and resource lifecycle."""

from fastapi.testclient import TestClient


def test_media_startup_health_and_shutdown(tmp_path, monkeypatch):
    monkeypatch.delenv("MEDIA_DATABASE_URL", raising=False)
    monkeypatch.delenv("MEDIA_DATABASE_PROVIDER", raising=False)
    from demo.media_api.app import create_app

    app = create_app(tmp_path, launch_workers=False)
    closed = []
    original = app.state.repo.close

    def close():
        closed.append(True)
        original()

    monkeypatch.setattr(app.state.repo, "close", close)
    with TestClient(app) as client:
        response = client.get("/api/media/health")
        assert response.status_code == 200
        assert response.json()["database_backend"] == "sqlite"
        assert client.get("/api/media/session").status_code == 401
    assert closed == [True]
