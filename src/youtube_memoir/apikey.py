"""The YouTube Data API key: Windows Credential Manager via keyring, environment override."""

from __future__ import annotations

import os

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

_SERVICE = "YouTube Memoir"
_USER = "youtube-data-api-key"
ENV_VAR = "MEMOIR_YOUTUBE_API_KEY"


def get_api_key() -> str | None:
    value = os.environ.get(ENV_VAR)
    if value:
        return value.strip()
    try:
        return keyring.get_password(_SERVICE, _USER)
    except KeyringError:
        return None


def set_api_key(value: str) -> None:
    keyring.set_password(_SERVICE, _USER, value.strip())


def clear_api_key() -> None:
    try:
        keyring.delete_password(_SERVICE, _USER)
    except PasswordDeleteError:
        pass


def key_source() -> str | None:
    """Where the key comes from, without revealing it: "environment", "credential store" or None."""
    if os.environ.get(ENV_VAR):
        return "environment"
    try:
        return "credential store" if keyring.get_password(_SERVICE, _USER) else None
    except KeyringError:
        return None
