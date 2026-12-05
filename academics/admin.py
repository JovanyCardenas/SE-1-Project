from django import forms
from django.contrib import admin
from django.db.models import Count
from django.urls import reverse
from django.utils.html import format_html

from core.admin_access import SuperuserReadOnlyAdmin

from .forms import CourseAssignmentForm
from .models import (
    Course, CourseAssignment, CourseEnrollment, CourseResource, CourseResourceFolder, SyllabusImport,
)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "section", "semester", "year", "enrollment_count")
    list_filter = ("year", "semester")
    search_fields = ("code", "name", "section")
    readonly_fields = ("related_records",)
    fields = ("code", "name", "section", "semester", "year", "related_records")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(enrollment_total=Count("enrollments"))

    @admin.display(description="Enrollments", ordering="enrollment_total")
    def enrollment_count(self, obj):
        return obj.enrollment_total

    @admin.display(description="Related records")
    def related_records(self, obj):
        if not obj.pk:
            return "Available after saving."
        kwargs = {"query": {"course__id__exact": obj.pk}}
        return format_html(
            '<a href="{}">Enrollments</a> · <a href="{}">Shared assignments</a>',
            reverse("admin:academics_courseenrollment_changelist", **kwargs),
            reverse("admin:academics_courseassignment_changelist", **kwargs),
        )


@admin.register(CourseEnrollment)
class CourseEnrollmentAdmin(admin.ModelAdmin):
    list_display = ("user", "course", "joined_at")
    list_select_related = ("user", "course")
    list_filter = ("course__year", "course__semester", ("course", admin.RelatedOnlyFieldListFilter))
    search_fields = ("user__username", "user__email", "course__code", "course__name")
    autocomplete_fields = ("user", "course")
    readonly_fields = ("joined_at",)
    date_hierarchy = "joined_at"
    ordering = ("-joined_at",)


@admin.register(CourseAssignment)
class CourseAssignmentAdmin(admin.ModelAdmin):
    form = CourseAssignmentForm
    list_display = ("title", "course", "item_type", "due_date", "verified_by")
    list_select_related = ("course", "verified_by")
    list_filter = ("item_type", ("course", admin.RelatedOnlyFieldListFilter), "due_date")
    search_fields = ("title", "course__code", "course__name", "verified_by__username")
    ordering = ("-due_date", "title")
    readonly_fields = ("course", "source_import", "source_page", "source", "verified_by", "created_at")
    fieldsets = (
        (None, {"fields": ("title", "course", "item_type", "due_date", "notes", "resource_links")}),
        ("Syllabus provenance", {
            "fields": ("source", "source_import", "source_page", "verified_by", "created_at"),
            "classes": ("collapse",),
        }),
    )

    def has_add_permission(self, request):
        return False


@admin.register(SyllabusImport)
class SyllabusImportAdmin(SuperuserReadOnlyAdmin):
    list_display = ("filename", "course", "uploaded_by", "status", "created_at", "published_at")
    list_filter = ("status", ("course", admin.RelatedOnlyFieldListFilter))
    list_select_related = ("course", "uploaded_by")
    search_fields = ("filename", "course__code", "course__name", "uploaded_by__username")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    fields = ("id", "filename", "course", "uploaded_by", "status", "created_at", "published_at")

    def get_queryset(self, request):
        return super().get_queryset(request).defer("candidates", "analysis")


@admin.register(CourseResourceFolder)
class CourseResourceFolderAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_published")
    list_filter = ("is_published",)
    search_fields = ("code", "name")
    fields = ("code", "name", "description", "is_published")


class CourseResourceAdminForm(forms.ModelForm):
    class Meta:
        model = CourseResource
        fields = "__all__"
        widgets = {"file": forms.FileInput}


@admin.register(CourseResource)
class CourseResourceAdmin(admin.ModelAdmin):
    form = CourseResourceAdminForm
    list_display = ("title", "folder", "author", "is_published", "created_at")
    list_select_related = ("folder", "author")
    list_filter = ("is_published", ("folder", admin.RelatedOnlyFieldListFilter))
    search_fields = ("title", "folder__code", "folder__name", "description", "author__username")
    autocomplete_fields = ("folder",)
    readonly_fields = ("author", "current_file", "created_at")
    fields = ("folder", "title", "description", "url", "current_file", "file", "author", "is_published", "created_at")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.author = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description="Current file")
    def current_file(self, obj):
        if obj and obj.file:
            return obj.file.name.rsplit("/", 1)[-1]
        return "No file"
