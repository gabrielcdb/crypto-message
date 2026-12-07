import pytest

from cryptomessage.config import ConfigError, load_firebase_config


def test_environment_variable_wins(tmp_path):
    (tmp_path / "config.ini").write_text("[firebase]\nurl = https://file.example\n")
    env = {"CRYPTOMESSAGE_FIREBASE_URL": "https://env.example", "CRYPTOMESSAGE_FIREBASE_AUTH": "T"}
    config = load_firebase_config(None, tmp_path, env)
    assert (config.url, config.auth_token) == ("https://env.example", "T")


def test_config_file_in_data_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    (data / "config.ini").write_text("[firebase]\nurl = https://file.example\nauth_token =\n")
    config = load_firebase_config(None, data, {})
    assert (config.url, config.auth_token) == ("https://file.example", None)


def test_explicit_file_must_exist(tmp_path):
    with pytest.raises(ConfigError):
        load_firebase_config(tmp_path / "missing.ini", tmp_path, {})


def test_missing_configuration_is_explained(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="CRYPTOMESSAGE_FIREBASE_URL"):
        load_firebase_config(None, tmp_path, {})


def test_file_without_url(tmp_path):
    path = tmp_path / "c.ini"
    path.write_text("[firebase]\n")
    with pytest.raises(ConfigError):
        load_firebase_config(path, tmp_path, {})
