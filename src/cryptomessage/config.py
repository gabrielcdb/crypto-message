"""Runtime configuration: where the relay database lives.

The Firebase URL is never hard-coded. It is read, in order of priority, from:

1. the ``CRYPTOMESSAGE_FIREBASE_URL`` environment variable
   (plus optional ``CRYPTOMESSAGE_FIREBASE_AUTH`` for a database secret / ID token);
2. a ``config.ini`` file (see ``config.example.ini``) given with ``--config``,
   found in the current directory, or in the data directory (``~/.cryptomessage``).
"""

from __future__ import annotations

import configparser
import os
from dataclasses import dataclass
from pathlib import Path

ENV_URL = "CRYPTOMESSAGE_FIREBASE_URL"
ENV_AUTH = "CRYPTOMESSAGE_FIREBASE_AUTH"
CONFIG_FILENAME = "config.ini"


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class FirebaseConfig:
    url: str
    auth_token: str | None = None


def candidate_files(explicit: Path | None, data_dir: Path) -> list[Path]:
    if explicit is not None:
        return [explicit]
    return [Path.cwd() / CONFIG_FILENAME, data_dir / CONFIG_FILENAME]


def load_firebase_config(
    explicit: Path | None,
    data_dir: Path,
    environ: dict[str, str] | None = None,
) -> FirebaseConfig:
    env = os.environ if environ is None else environ
    if env.get(ENV_URL):
        return FirebaseConfig(env[ENV_URL].strip(), env.get(ENV_AUTH) or None)

    for path in candidate_files(explicit, data_dir):
        if not path.is_file():
            if explicit is not None:
                raise ConfigError(f"Config file not found: {path}")
            continue
        parser = configparser.ConfigParser()
        parser.read(path, encoding="utf-8")
        url = parser.get("firebase", "url", fallback="").strip()
        if not url:
            raise ConfigError(f"{path} has no [firebase] url")
        token = parser.get("firebase", "auth_token", fallback="").strip() or None
        return FirebaseConfig(url, token)

    raise ConfigError(
        f"No Firebase database configured. Set {ENV_URL} or create {CONFIG_FILENAME} "
        "from config.example.ini (or run with --backend memory to try the app offline)."
    )
