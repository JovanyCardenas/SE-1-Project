from django.contrib import admin

from .models import Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "major", "year", "graduation_year", "email_reminders_enabled")
    list_select_related = ("user",)
    list_filter = ("year", "public_profile", "email_reminders_enabled")
    search_fields = ("user__username", "user__email", "display_name", "major", "discord_username")
    autocomplete_fields = ("user",)
    ordering = ("user__username",)
    readonly_fields = (
        "created_at", "updated_at", "email_reminders_enabled", "reminder_source", "reminder_timing",
    )
    fieldsets = (
        ("Profile", {"fields": ("user", "display_name", "bio", "public_profile")}),
        ("Academics", {"fields": ("major", "year", "graduation_year")}),
        ("Contact", {"fields": ("school_email", "discord_username", "linkedin_url")}),
        ("Preferences", {"fields": (
            "theme", "calendar_view", "email_reminders_enabled", "reminder_source", "reminder_timing",
        )}),
        ("Record dates", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="Reminder timing")
    def reminder_timing(self, obj):
        if obj and obj.reminder_days:
            labels = ("On the due date" if day == 0 else f"{day} day{'s' if day != 1 else ''} before"
                      for day in sorted(obj.reminder_days))
            return ", ".join(labels)
        return "None selected"
