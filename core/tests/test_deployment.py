import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse


class DeploymentTests(TestCase):
    @override_settings(
        SECURE_SSL_REDIRECT=True,
        SECURE_REDIRECT_EXEMPT=[r"^healthz/$"],
    )
    def test_healthz_is_public_and_contains_no_business_data(self):
        response = self.client.get(reverse("healthz"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "service": "fresh-orange"})

    def test_ensure_superuser_creates_once_and_never_resets_password(self):
        env = {
            "DJANGO_SUPERUSER_USERNAME": "owner",
            "DJANGO_SUPERUSER_PASSWORD": "a-very-long-test-password",
            "DJANGO_SUPERUSER_EMAIL": "owner@example.com",
        }
        with patch.dict(os.environ, env, clear=False):
            call_command("ensure_superuser")
        user = get_user_model().objects.get(username="owner")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.check_password("a-very-long-test-password"))
        self.assertEqual(user.employee_profile.role, "admin")

        env["DJANGO_SUPERUSER_PASSWORD"] = "a-different-long-password"
        with patch.dict(os.environ, env, clear=False):
            call_command("ensure_superuser")
        user.refresh_from_db()
        self.assertTrue(user.check_password("a-very-long-test-password"))
        self.assertFalse(user.check_password("a-different-long-password"))
