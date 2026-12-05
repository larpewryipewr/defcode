import os
import unittest
from unittest.mock import patch

from defcode.config import default_config, set_provider
from defcode.credentials import saved_key, store_key
from defcode.providers import _api_key


class CredentialTests(unittest.TestCase):
    def test_api_key_is_scoped_to_endpoint_and_environment_overrides_it(self):
        config = default_config()
        set_provider(config, "openai")
        entries = {}
        with patch("defcode.credentials._backend") as backend, patch.dict(os.environ, {}, clear=True):
            backend.return_value.set_password.side_effect = lambda service, account, key: entries.update({(service, account): key})
            backend.return_value.get_password.side_effect = lambda service, account: entries.get((service, account))
            store_key(config, "sample-secret")
            self.assertEqual(_api_key(config.copy()), "sample-secret")
            self.assertEqual(saved_key(dict(config, base_url="https://another.example")), "")
            os.environ["OPENAI_API_KEY"] = "override"
            self.assertEqual(_api_key(config), "override")

    def test_unavailable_wallet_does_not_report_success(self):
        config = default_config()
        set_provider(config, "openai")
        with patch("defcode.credentials._backend", side_effect=RuntimeError):
            with self.assertRaisesRegex(ValueError, "Cannot save"):
                store_key(config, "sample-secret")
            self.assertEqual(saved_key(config), "")
