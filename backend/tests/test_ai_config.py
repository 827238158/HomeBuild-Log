from __future__ import annotations

import json
from pathlib import Path

from app.core.config import SecretsConfig, _hash_password
from tests.runtime import temporary_root


def _config_dir(ai: dict) -> Path:
    config_dir = temporary_root() / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "secrets.json").write_text(
        json.dumps(
            {
                "admin_password_hash": _hash_password("password"),
                "jwt_secret": bytes(50).hex(),
                "ai": ai,
            }
        ),
        encoding="utf-8",
    )
    return config_dir


def test_ai_config_without_key_effectively_disables_ai() -> None:
    config = SecretsConfig(
        _config_dir(
            {
                "enabled": True,
                "provider_order": ["deepseek", "mimo"],
                "providers": {},
            }
        )
    ).get_ai_config()

    assert config.enabled is False
    assert config.providers["deepseek"].model == "deepseek-flash"
    assert config.providers["mimo"].model == "mimo-v2.6-pro"
    assert config.providers["mimo"].auth_style == "api-key"


def test_environment_key_overrides_file(monkeypatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "environment-key")
    config = SecretsConfig(
        _config_dir(
            {
                "enabled": True,
                "provider_order": ["deepseek"],
                "timeout_seconds": 30,
                "providers": {"deepseek": {"api_key": "file-key"}},
            }
        )
    ).get_ai_config()

    assert config.enabled is True
    assert config.providers["deepseek"].api_key == "environment-key"


def test_default_order_and_explicit_override() -> None:
    assert SecretsConfig(_config_dir({})).get_ai_config().provider_order == ("deepseek", "mimo")
    config = SecretsConfig(_config_dir({"provider_order": ["mimo", "deepseek"]}))
    assert config.get_ai_config().provider_order == ("mimo", "deepseek")
