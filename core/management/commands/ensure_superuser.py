"""Create the initial Super Admin from environment variables, idempotently.

Used during hosted deployment so the owner never has to open a server shell.
Set DJANGO_SUPERUSER_USERNAME and DJANGO_SUPERUSER_PASSWORD (and optionally
DJANGO_SUPERUSER_EMAIL) in the hosting provider's environment settings.

Safety properties:
- If the variables are absent, this command does nothing.
- If the user already exists, the password is NOT reset. This prevents a
  later redeploy from silently changing the owner's password back.
- After the first successful deployment, remove DJANGO_SUPERUSER_PASSWORD
  from the hosting environment.
"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from core.models import EmployeeProfile


class Command(BaseCommand):
    help = "Create the initial Super Admin from DJANGO_SUPERUSER_* environment variables"

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "").strip()

        if not username and not password:
            self.stdout.write("DJANGO_SUPERUSER_* not set; skipping Super Admin creation.")
            return
        if not username or not password:
            raise CommandError(
                "Set both DJANGO_SUPERUSER_USERNAME and DJANGO_SUPERUSER_PASSWORD, or neither."
            )
        if len(password) < 12:
            raise CommandError("DJANGO_SUPERUSER_PASSWORD must be at least 12 characters.")

        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "email": email,
                "first_name": "Hassen",
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        if created:
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Created Super Admin '{username}'."))
        else:
            # Never reset an existing password during a redeploy.
            changed = []
            for field, value in (
                ("is_staff", True),
                ("is_superuser", True),
                ("is_active", True),
            ):
                if getattr(user, field) is not value:
                    setattr(user, field, value)
                    changed.append(field)
            if email and not user.email:
                user.email = email
                changed.append("email")
            if changed:
                user.save(update_fields=changed)
            self.stdout.write(
                f"Super Admin '{username}' already exists; password left unchanged."
            )

        EmployeeProfile.objects.update_or_create(
            user=user,
            defaults={"role": "admin", "is_active_employee": True},
        )
