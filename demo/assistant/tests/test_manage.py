from types import SimpleNamespace

import pytest

from demo.assistant.manage import migrate
from demo.assistant.settings import Settings


def test_database_setup_rejects_a_different_admin_target_before_connecting(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("No database connection should be made")

    monkeypatch.setattr("psycopg.connect", blocked)
    config = Settings(
        {
            "ASSISTANT_DATABASE_URL": "host=expected dbname=gradient_media user=media_assistant password=test",
            "ASSISTANT_ADMIN_DATABASE_URL": "host=other dbname=gradient_media user=admin password=test",
        }
    )
    with pytest.raises(ValueError, match="same host and database"):
        migrate(config)


@pytest.mark.parametrize("fails", [False, True])
def test_check_closes_its_database_pool_on_success_and_error(
    monkeypatch, capsys, fails
):
    from demo.assistant.manage import main

    closed = []
    engine = SimpleNamespace(
        store=SimpleNamespace(close=lambda: closed.append(True)),
        embeddings=SimpleNamespace(profile=SimpleNamespace(fingerprint="test")),
    )
    if fails:
        engine.embeddings = None
    monkeypatch.setattr(Settings, "build", lambda self: engine)
    monkeypatch.setattr("sys.argv", ["manage", "check"])
    if fails:
        with pytest.raises(SystemExit):
            main()
    else:
        main()
    assert closed == [True]
    assert ("error_type" in capsys.readouterr().out) == fails
