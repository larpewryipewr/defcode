"""Provider credentials in the user's operating-system keyring."""

import json
import os
import sys


def _backend():
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring
        return WinVaultKeyring()
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring
        return Keyring()
    from keyring.backends.SecretService import Keyring
    return Keyring()


def _account(config):
    url = config["base_url"]
    if config["provider"] == "defcode-free" and not url:
        url = os.environ.get("DEFCODE_FREE_URL", "")
    return json.dumps([config["provider"], url.strip().rstrip("/"), config["api_key_env"]])


def saved_key(config):
    try:
        return _backend().get_password("DefCode", _account(config)) or ""
    except Exception:
        # An unavailable desktop wallet must still allow environment-only use.
        return ""


def store_key(config, secret):
    if not config.get("api_key_env") or not secret.strip():
        raise ValueError("Select a provider that uses an API key and enter a non-empty key.")
    try:
        _backend().set_password("DefCode", _account(config), secret.strip())
    except Exception:
        raise ValueError("Cannot save the key. Unlock the operating system credential store and retry.") from None
