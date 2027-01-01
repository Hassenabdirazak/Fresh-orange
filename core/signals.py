from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import EmployeeProfile, log_activity

@receiver(post_save, sender=get_user_model())
def ensure_profile(sender, instance, created, **kwargs):
    EmployeeProfile.objects.get_or_create(
        user=instance,
        defaults={'role': 'admin' if instance.is_superuser else 'employee'})

@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    log_activity(user, 'Logged in', 'auth', user.username, request)

@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if user:
        log_activity(user, 'Logged out', 'auth', user.username, request)
