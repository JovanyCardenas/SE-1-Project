import uuid

from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

# Create your models here.

# This model is for admins to be able to toggle what features are active at all times
class FeatureToggle(models.Model):
    RESOURCE_HUB = "enable_hub"
    GOOGLE_CALENDAR_SYNC = "enable_google_calendar"
    name = models.CharField(max_length=100, unique=True, help_text="Human-readable name")
    slug = models.SlugField(max_length=50, unique=True, help_text="Identifier used in code/templates")
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.name} ({'ON' if self.is_active else 'OFF'})"

class DemoAccount(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    password_token = models.CharField(max_length=64, blank=True, editable=False)


class SystemSetting(models.Model):
    maintenance_mode = models.BooleanField(default=False)
    maintenance_message = models.TextField(default="We are currently performing scheduled maintenance. Please check back shortly.")

    def save(self, *args, **kwargs):
        # Guarantee singleton pattern
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

class SiteBanner(models.Model):
    BANNER_TYPES = (
        ("info", "Information (Blue)"),
        ("warning", "Warning (Amber)"),
        ("danger", "Alert / Critical (Red)"),
        ("success", "Success (Green)"),
    )
    message = models.CharField(max_length=255)
    banner_type = models.CharField(max_length=10, choices=BANNER_TYPES, default="info")
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.get_banner_type_display()}] {self.message[:40]}"

class AssignmentReminderDelivery(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    reminder_date = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "reminder_date"], name="unique_daily_assignment_reminder"),
        ]


class GoogleCalendarConnection(models.Model):
    class Source(models.TextChoices):
        ALL = "all", "All assignments"
        PERSONAL = "personal", "Personal assignments"
        COURSES = "courses", "Shared course items"

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    google_subject = models.CharField(max_length=255, unique=True)
    encrypted_refresh_token = models.TextField(editable=False)
    calendar_id = models.CharField(max_length=255, blank=True)
    export_key = models.UUIDField(default=uuid.uuid4, editable=False)
    source = models.CharField(max_length=8, choices=Source.choices, default=Source.ALL)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    sync_started_at = models.DateTimeField(null=True, blank=True, editable=False)
    needs_reconnect = models.BooleanField(default=False)
