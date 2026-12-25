import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


class DeploymentSecuritySettingsTests(unittest.TestCase):
    def load_settings(self, **overrides):
        environment = os.environ.copy()
        for key in (
            "SECURE_SSL_REDIRECT",
            "SECURE_HSTS_SECONDS",
            "SECURE_HSTS_INCLUDE_SUBDOMAINS",
            "SECURE_HSTS_PRELOAD",
        ):
            environment.pop(key, None)
        environment.update({
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "SECRET_KEY": "deployment-settings-test-secret-that-is-long-and-random-looking-7392",
            "DOCUMENT_ENCRYPTION_KEYS": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=",
            "DEBUG": "False",
            "ALLOWED_HOSTS": "worksphere.example.invalid",
            "TRUST_PROXY_SSL": "True",
            "REDIS_URL": "redis://127.0.0.1:6379/0",
            "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            **overrides,
        })
        output = subprocess.check_output(
            [sys.executable, "-c", (
                "import json; from django.conf import settings; "
                "print(json.dumps({key: getattr(settings, key) for key in "
                "('SECURE_SSL_REDIRECT', 'SECURE_HSTS_SECONDS', "
                "'SECURE_HSTS_INCLUDE_SUBDOMAINS', 'SECURE_HSTS_PRELOAD', "
                "'CSRF_TRUSTED_ORIGINS')}))"
            )],
            env=environment,
            stderr=subprocess.STDOUT,
            text=True,
        )
        return json.loads(output)

    def test_production_defaults_redirect_https_and_hsts_can_be_enabled_explicitly(self):
        values = self.load_settings(
            SECURE_HSTS_SECONDS="15552000",
            SECURE_HSTS_INCLUDE_SUBDOMAINS="True",
            SECURE_HSTS_PRELOAD="False",
        )

        self.assertTrue(values["SECURE_SSL_REDIRECT"])
        self.assertEqual(values["SECURE_HSTS_SECONDS"], 15552000)
        self.assertTrue(values["SECURE_HSTS_INCLUDE_SUBDOMAINS"])
        self.assertFalse(values["SECURE_HSTS_PRELOAD"])

    def test_http_only_test_or_development_runtime_can_disable_redirect(self):
        values = self.load_settings(SECURE_SSL_REDIRECT="False")

        self.assertFalse(values["SECURE_SSL_REDIRECT"])
        self.assertEqual(values["SECURE_HSTS_SECONDS"], 0)

    def test_https_redirect_requires_trusted_proxy_configuration(self):
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            self.load_settings(TRUST_PROXY_SSL="False", SECURE_SSL_REDIRECT="True")

        self.assertIn("Set TRUST_PROXY_SSL=True", failure.exception.output)

    def test_local_vite_origins_are_trusted_only_in_debug_and_explicit_origins_are_supported(self):
        development = self.load_settings(DEBUG="True")
        production = self.load_settings(
            CSRF_TRUSTED_ORIGINS="https://portal.example.invalid,http://127.0.0.1:4173"
        )

        self.assertIn("http://127.0.0.1:5174", development["CSRF_TRUSTED_ORIGINS"])
        self.assertIn("http://localhost:5174", development["CSRF_TRUSTED_ORIGINS"])
        self.assertNotIn("http://127.0.0.1:5174", production["CSRF_TRUSTED_ORIGINS"])
        self.assertEqual(
            production["CSRF_TRUSTED_ORIGINS"],
            ["https://portal.example.invalid", "http://127.0.0.1:4173"],
        )

    def test_neon_database_url_keeps_tls_and_uses_short_serverless_connections(self):
        environment = os.environ.copy()
        environment.update({
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            "SECRET_KEY": "deployment-settings-test-secret-that-is-long-and-random-looking-7392",
            "DOCUMENT_ENCRYPTION_KEYS": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=",
            "DEBUG": "False",
            "ALLOWED_HOSTS": "worksphere.example.invalid",
            "TRUST_PROXY_SSL": "True",
            "REDIS_URL": "redis://127.0.0.1:6379/0",
            "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
            "DB_CONN_MAX_AGE": "0",
            "DATABASE_URL": (
                "postgresql://neon-user:p%40ss@ep-example-pooler.region.aws.neon.tech/worksphere"
                "?sslmode=require&channel_binding=require"
            ),
        })
        output = subprocess.check_output(
            [sys.executable, "-c", (
                "import json; from django.conf import settings; "
                "db = settings.DATABASES['default']; "
                "print(json.dumps({key: db[key] for key in "
                "('ENGINE', 'NAME', 'USER', 'PASSWORD', 'HOST', 'PORT', 'OPTIONS', 'CONN_MAX_AGE')}))"
            )],
            env=environment,
            stderr=subprocess.STDOUT,
            text=True,
        )
        database = json.loads(output)
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(database["NAME"], "worksphere")
        self.assertEqual(database["PASSWORD"], "p@ss")
        self.assertEqual(database["PORT"], "5432")
        self.assertEqual(database["OPTIONS"], {"sslmode": "require", "channel_binding": "require"})
        self.assertEqual(database["CONN_MAX_AGE"], 0)


if __name__ == "__main__":
    unittest.main()
