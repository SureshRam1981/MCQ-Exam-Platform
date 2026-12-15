from app.core.config import Settings


def test_settings_default_to_local_sqlite():
    settings = Settings(_env_file=None)
    assert settings.database_url.startswith("sqlite:///")
    assert settings.host == "127.0.0.1"
