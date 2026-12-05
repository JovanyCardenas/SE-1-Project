from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .admin_access import SuperuserReadOnlyAdmin
from .models import (
    AssignmentReminderDelivery, DemoAccount, FeatureToggle,
    GoogleCalendarConnection, SiteBanner, SystemSetting,
)


@admin.register(FeatureToggle)
class FeatureToggleAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active")
    list_editable = ("is_active",)
    list_filter = ("is_active",)
    search_fields = ("name", "slug", "description")
    ordering = ("name",)


@admin.register(SiteBanner)
class SiteBannerAdmin(admin.ModelAdmin):
    list_display = ("message", "banner_type", "is_active", "created_at")
    list_filter = ("banner_type", "is_active")
    search_fields = ("message",)
    ordering = ("-created_at",)
    readonly_fields = ("is_active", "created_at", "publishing_controls")
    fields = ("message", "banner_type", "is_active", "created_at", "publishing_controls")

    @admin.display(description="Publishing")
    def publishing_controls(self, obj):
        return format_html('<a href="{}">Open publishing controls</a>', reverse("admin_tools"))


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = ("label", "maintenance_mode")

    @admin.display(description="Setting")
    def label(self, obj):
        return "Maintenance settings"
    fields = ("maintenance_mode", "maintenance_message")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(GoogleCalendarConnection)
class GoogleCalendarConnectionAdmin(SuperuserReadOnlyAdmin):
    list_display = ("user", "source", "last_synced_at", "needs_reconnect")
    list_select_related = ("user",)
    list_filter = ("source", "needs_reconnect")
    search_fields = ("user__username", "user__email")
    ordering = ("-last_synced_at", "user__username")
    fields = ("user", "source", "last_synced_at", "needs_reconnect")

    def get_queryset(self, request):
        return super().get_queryset(request).defer("encrypted_refresh_token", "google_subject", "export_key")


@admin.register(AssignmentReminderDelivery)
class AssignmentReminderDeliveryAdmin(SuperuserReadOnlyAdmin):
    list_display = ("user", "reminder_date")
    list_select_related = ("user",)
    search_fields = ("user__username", "user__email")
    date_hierarchy = "reminder_date"
    ordering = ("-reminder_date", "user__username")
    fields = ("user", "reminder_date")


@admin.register(DemoAccount)
class DemoAccountAdmin(SuperuserReadOnlyAdmin):
    list_display = ("user",)
    list_select_related = ("user",)
    search_fields = ("user__username",)
    fields = ("user",)

    def get_queryset(self, request):
        return super().get_queryset(request).defer("password_token")
