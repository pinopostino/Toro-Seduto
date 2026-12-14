"""API keys live in the OS credential store (Windows Credential Manager, macOS Keychain,
Secret Service on Linux) via `keyring`. Never in the repo, never in logs, never in prompts.

Environment variables are a fallback (CI, servers); `toro doctor` warns when they are used.
"""
import os

import keyring
from keyring.errors import KeyringError

SERVICE = "toro-seduto"
ENV_FALLBACK = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai_compat": "TORO_OPENAI_COMPAT_API_KEY",
}
# Any other key_name `foo` is also read from FOO_API_KEY (e.g. OPENROUTER_API_KEY, GEMINI_API_KEY).


def set_key(provider: str, value: str) -> None:
    keyring.set_password(SERVICE, provider, value.strip())


def delete_key(provider: str) -> bool:
    try:
        keyring.delete_password(SERVICE, provider)
        return True
    except KeyringError:
        return False


def get_key(provider: str) -> tuple[str | None, str]:
    """Return (key, origin) where origin is 'keyring', 'env' or 'none'."""
    try:
        value = keyring.get_password(SERVICE, provider)
    except KeyringError:
        value = None
    if value:
        return value, "keyring"
    for env in (ENV_FALLBACK.get(provider), f"{provider.upper()}_API_KEY"):
        if env and os.environ.get(env):
            return os.environ[env], "env"
    return None, "none"


def masked(value: str | None) -> str:
    if not value:
        return "-"
    return f"{value[:6]}…{value[-4:]}" if len(value) > 12 else "set"
