from django.db import models
from django.conf import settings

class Profile(models.Model):
    YEAR_CHOICES = [
        ("freshman", "Freshman"),
        ("sophomore", "Sophomore"),
        ("junior", "Junior"),
        ("senior", "Senior"),
        ("graduate", "Graduate"),
        ("other", "Other"),
    ]

    class Theme(models.TextChoices):
        SYSTEM = "system", "Follow device"
        LIGHT = "light", "Light"
        DARK = "dark", "Dark"

    class CalendarView(models.TextChoices):
        SCHEDULE = "schedule", "Schedule"
        WEEK = "week", "Week"
        MONTH = "month", "Month"

    class ReminderSource(models.TextChoices):
        ALL = "all", "Personal and shared assignments"
        PERSONAL = "personal", "Personal assignments"
        COURSES = "courses", "Shared course items"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    email_reminders_enabled = models.BooleanField(default=False)
    reminder_days = models.JSONField(default=list, blank=True)
    reminder_source = models.CharField(max_length=8, choices=ReminderSource.choices, default=ReminderSource.ALL)
    theme = models.CharField(max_length=6, choices=Theme.choices, default=Theme.SYSTEM)
    calendar_view = models.CharField(max_length=8, choices=CalendarView.choices, default=CalendarView.SCHEDULE)
    display_name = models.CharField(max_length=100, blank=True)
    school_email = models.EmailField(blank=True)
    major = models.CharField(max_length=100, blank=True)
    year = models.CharField(max_length=20, choices=YEAR_CHOICES, blank=True)
    graduation_year = models.PositiveIntegerField(blank=True, null=True)
    bio = models.TextField(blank=True)
    discord_username = models.CharField(max_length=100, blank=True)
    linkedin_url = models.URLField(blank=True)
    public_profile = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True, editable=False)

    def __str__(self):
        return self.display_name or self.user.username