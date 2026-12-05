import uuid
from pathlib import PurePath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.core.validators import MaxValueValidator, MinValueValidator, URLValidator
from django.db import models


class Course(models.Model):
    SEMESTERS = [(value, value.title()) for value in ("spring", "summer", "fall", "winter")]

    name = models.CharField(max_length=200)
    code = models.CharField(max_length=30)
    section = models.CharField(max_length=20)
    semester = models.CharField(max_length=10, choices=SEMESTERS)
    year = models.PositiveIntegerField(validators=[MinValueValidator(2000), MaxValueValidator(2100)])

    class Meta:
        ordering = ["-year", "semester", "code", "section"]
        constraints = [
            models.UniqueConstraint(fields=["code", "section", "semester", "year"], name="unique_course_offering")
        ]

    def __str__(self):
        return f"{self.code}-{self.section} · {self.get_semester_display()} {self.year}"


class CourseEnrollment(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="enrollments")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "course"], name="unique_course_enrollment")]


class SyllabusImport(models.Model):
    """Private, persistent review draft. The original PDF is not publicly stored."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Awaiting review"
        PUBLISHED = "published", "Published"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="syllabus_imports")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    filename = models.CharField(max_length=255)
    file_hash = models.CharField(max_length=64)
    candidates = models.JSONField(default=list)
    analysis = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)


class CourseAssignment(models.Model):
    class Kind(models.TextChoices):
        ASSIGNMENT = "assignment", "Assignment"
        QUIZ = "quiz", "Quiz"
        EXAM = "exam", "Exam"
        PROJECT = "project", "Project"
        LAB = "lab", "Lab"
        PRESENTATION = "presentation", "Presentation"
        EVENT = "event", "Course event / deadline"
        CLASS_SESSION = "class_session", "Class session"

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="assignments")
    title = models.CharField(max_length=200)
    item_type = models.CharField(max_length=20, choices=Kind.choices)
    due_date = models.DateField(null=True, blank=True)
    schedule_details = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True, max_length=2000)
    resource_links = models.TextField(blank=True, max_length=2500)
    source = models.CharField(max_length=20, default="SYLLABUS", editable=False)
    source_import = models.ForeignKey(SyllabusImport, on_delete=models.SET_NULL, null=True, related_name="assignments")
    source_text = models.TextField(blank=True)
    source_page = models.PositiveIntegerField(null=True, blank=True)
    fingerprint = models.CharField(max_length=64, editable=False)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due_date", "title"]
        constraints = [models.UniqueConstraint(fields=["course", "fingerprint"], name="unique_syllabus_assignment")]

    def __str__(self):
        return self.title


class CourseResourceFolder(models.Model):
    code = models.CharField(max_length=30, unique=True, help_text="For example, CMPE 131.")
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["code"]

    def clean(self):
        super().clean()
        self.code = " ".join(self.code.upper().split())

    def __str__(self):
        return f"{self.code} · {self.name}"


def course_resource_storage():
    return storages["course_resources"]


def course_resource_path(instance, filename):
    return f"{uuid.uuid4().hex}/{PurePath(filename).name}"


def limit_course_resource_size(file):
    if file.size > 25 * 1024 * 1024:
        raise ValidationError("Files must be 25 MB or smaller.")


class CourseResource(models.Model):
    folder = models.ForeignKey(CourseResourceFolder, on_delete=models.CASCADE, related_name="resources")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="posted_course_resources",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, help_text="Add notes or describe the file or link.")
    url = models.URLField(blank=True, validators=[URLValidator(schemes=["http", "https"])])
    file = models.FileField(
        storage=course_resource_storage, upload_to=course_resource_path,
        blank=True, max_length=255, validators=[limit_course_resource_size],
    )
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title", "pk"]

    def clean(self):
        super().clean()
        if not (self.description.strip() or self.url or self.file):
            raise ValidationError("Add a note, a link, or a file.")

    def __str__(self):
        return self.title


class CourseResourceBookmark(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    resource = models.ForeignKey(CourseResource, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["user", "resource"], name="unique_course_resource_bookmark"),
        ]

    @classmethod
    def visible_for(cls, user):
        return cls.objects.filter(
            user=user, resource__is_published=True, resource__folder__is_published=True,
        ).select_related("resource__folder", "resource__author")
