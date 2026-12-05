from django.contrib import admin

from core.admin_access import SuperuserReadOnlyAdmin

from .models import PersonalTask


@admin.register(PersonalTask)
class PersonalTaskAdmin(SuperuserReadOnlyAdmin):
    list_display = ("title", "owner", "course", "due_date", "completed")
    list_select_related = ("owner", "course")
    list_filter = ("completed", "due_date", ("course", admin.RelatedOnlyFieldListFilter))
    search_fields = ("title", "owner__username", "owner__email", "course__code")
    ordering = ("completed", "-due_date", "title")
    fields = ("title", "owner", "course", "due_date", "completed", "notes", "resource_links")
