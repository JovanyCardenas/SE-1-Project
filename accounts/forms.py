from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import *


class RegisterForm(UserCreationForm):
    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]


class PlannerSettingsForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["theme", "calendar_view"]
        labels = {"theme": "Color theme", "calendar_view": "Default calendar view"}
        help_texts = {
            "theme": "Follow device uses your operating system's light or dark appearance.",
            "calendar_view": "Choose what opens when you select Calendar in the navigation.",
        }


class ReminderSettingsForm(forms.ModelForm):
    reminder_days = forms.TypedMultipleChoiceField(
        label="Remind me", required=False, coerce=int,
        choices=[(0, "On the due date"), (1, "1 day before"), *[(day, f"{day} days before") for day in range(2, 8)]],
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Profile
        fields = ["email_reminders_enabled", "reminder_source", "reminder_days"]
        labels = {"email_reminders_enabled": "Send assignment reminders", "reminder_source": "Include"}

    def clean(self):
        values = super().clean()
        if values.get("email_reminders_enabled"):
            if not self.instance.user.email:
                self.add_error("email_reminders_enabled", "Add an account email before enabling reminders.")
            if not values.get("reminder_days") and "reminder_days" not in self.errors:
                self.add_error("reminder_days", "Choose at least one reminder time.")
        return values


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = [
                "display_name",
                "school_email",
                "major",
                "year",
                "graduation_year",
                "bio",
                "discord_username",
                "linkedin_url",
                "public_profile",
            ]