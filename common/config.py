"""config/skysentinel.toml dosyasını okur."""
from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "skysentinel.toml"


@lru_cache(maxsize=1)
def load(path: str | Path = CONFIG_PATH) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def session_id() -> bytes:
    sid = bytes.fromhex(load()["session"]["session_id"])
    assert len(sid) == 8, "session_id 8 bayt olmalı"
    return sid


def load_key() -> bytes:
    """keys/dev_key.hex dosyasından 16 baytlık anahtarı okur."""
    key_path = ROOT / load()["session"]["key_file"]
    if not key_path.exists():
        raise FileNotFoundError(
            f"{key_path} yok. Önce: python -m common.keygen > {key_path.relative_to(ROOT)}"
        )
    key = bytes.fromhex(key_path.read_text().strip())
    assert len(key) == 16, "Ascon-AEAD128 anahtarı 16 bayt olmalı"
    return key
