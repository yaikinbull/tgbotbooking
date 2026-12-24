from config import Settings, secrets_directory


def test_project_secrets(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for name in ("BOT_TOKEN", "ADMIN_CHAT_ID", "SPREADSHEET_ID", "CREDENTIALS_PATH"):
        monkeypatch.delenv(name, raising=False)
    directory = tmp_path / "example-project"
    directory.mkdir()
    monkeypatch.setenv("BOT_SECRETS_DIR", str(directory))
    assert secrets_directory() == directory
    monkeypatch.setitem(Settings.model_config, "secrets_dir", directory)
    (directory / "BOT_TOKEN").write_text("offline-file\n")
    (directory / "ADMIN_CHAT_ID").write_text("42")
    (directory / "SPREADSHEET_ID").write_text("demo")
    (directory / "credentials.json").write_text("{}")
    (tmp_path / ".env").write_text("BOT_TOKEN=\nCREDENTIALS_PATH=credentials.json\n")
    settings = Settings(use_mock_sheets=False)
    assert settings.bot_token.get_secret_value() == "offline-file"
    assert settings.admin_chat_id == 42
    assert settings.credentials_path == directory / "credentials.json"
    assert "offline-file" not in repr(settings)
    (tmp_path / ".env").write_text("BOT_TOKEN=offline-dotenv")
    assert Settings(use_mock_sheets=True).bot_token.get_secret_value() == "offline-dotenv"
    monkeypatch.setenv("BOT_TOKEN", "offline-process")
    assert Settings(use_mock_sheets=True).bot_token.get_secret_value() == "offline-process"
