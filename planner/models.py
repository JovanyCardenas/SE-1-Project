from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db.models.functions import Lower
from django.db import models


class PersonalTask(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    course = models.ForeignKey("academics.Course", null=True, blank=True, on_delete=models.SET_NULL)
    title = models.CharField(max_length=200)
    due_date = models.DateField(null=True, blank=True)
    completed = models.BooleanField(default=False)
    estimated_minutes = models.PositiveIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(10080)],
    )
    notes = models.TextField(blank=True, max_length=2000)
    resource_links = models.TextField(blank=True, max_length=2500)

    class Meta:
        ordering = ["completed", "due_date", "pk"]


class SharedAssignmentEstimate(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    assignment = models.ForeignKey("academics.CourseAssignment", on_delete=models.CASCADE)
    minutes = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(10080)])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "assignment"], name="unique_shared_assignment_estimate"),
        ]


class GradeCategory(models.Model):
    enrollment = models.ForeignKey("academics.CourseEnrollment", on_delete=models.CASCADE, related_name="grade_categories")
    name = models.CharField(max_length=80)
    weight = models.DecimalField(
        max_digits=5, decimal_places=2, validators=[MinValueValidator(0), MaxValueValidator(100)],
    )

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(Lower("name"), "enrollment", name="unique_grade_category_name"),
        ]

    def __str__(self):
        return self.name


class GradeEntry(models.Model):
    enrollment = models.ForeignKey("academics.CourseEnrollment", on_delete=models.CASCADE, related_name="grade_entries")
    category = models.ForeignKey(GradeCategory, on_delete=models.RESTRICT, related_name="entries")
    shared_assignment = models.ForeignKey("academics.CourseAssignment", on_delete=models.SET_NULL, null=True, blank=True)
    personal_task = models.ForeignKey(PersonalTask, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=200)
    points_possible = models.DecimalField(
        max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))],
    )
    score = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
    )

    class Meta:
        ordering = ["title", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(shared_assignment__isnull=True) | models.Q(personal_task__isnull=True),
                name="grade_entry_has_at_most_one_assignment",
            ),
            models.UniqueConstraint(fields=["enrollment", "shared_assignment"], name="unique_grade_for_shared_assignment"),
            models.UniqueConstraint(fields=["enrollment", "personal_task"], name="unique_grade_for_personal_task"),
        ]

    def clean(self):
        super().clean()
        if self.category_id and self.enrollment_id and self.category.enrollment_id != self.enrollment_id:
            raise ValidationError({"category": "Select a category from this gradebook."})

    def __str__(self):
        return self.title


class SharedAssignmentCompletion(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    assignment = models.ForeignKey("academics.CourseAssignment", on_delete=models.CASCADE)
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "assignment"], name="unique_shared_assignment_completion"),
        ]
