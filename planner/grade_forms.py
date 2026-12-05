from django import forms

from academics.models import CourseAssignment

from .models import GradeCategory, GradeEntry, PersonalTask


class GradeCategoryForm(forms.ModelForm):
    class Meta:
        model = GradeCategory
        fields = ("name", "weight")
        labels = {"weight": "Weight (%)"}
        help_texts = {"weight": "For example, enter 30 for a category worth 30% of the course."}

    def clean_name(self):
        name = self.cleaned_data["name"]
        existing = GradeCategory.objects.filter(enrollment=self.instance.enrollment, name__iexact=name)
        if existing.exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A category with this name already exists.")
        return name


class GradeEntryForm(forms.ModelForm):
    title = forms.CharField(max_length=200, required=False)
    assignment = forms.ChoiceField(required=False, label="Link an assignment")

    class Meta:
        model = GradeEntry
        fields = ("assignment", "category", "title", "points_possible", "score")
        help_texts = {
            "score": "Leave blank for an ungraded item. A score of zero counts toward your grade.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        enrollment = self.instance.enrollment
        self.fields["category"].queryset = enrollment.grade_categories.all()
        self.assignments = {}
        if self.instance.pk:
            self.fields.pop("assignment")
            return

        self.fields["title"].help_text = "Optional when you link an assignment."
        used = enrollment.grade_entries
        shared = CourseAssignment.objects.filter(course_id=enrollment.course_id).exclude(
            pk__in=used.filter(shared_assignment__isnull=False).values("shared_assignment_id"),
        )
        personal = PersonalTask.objects.filter(owner=enrollment.user, course_id=enrollment.course_id).exclude(
            pk__in=used.filter(personal_task__isnull=False).values("personal_task_id"),
        )
        self.assignments.update((f"shared:{item.pk}", item) for item in shared)
        self.assignments.update((f"personal:{item.pk}", item) for item in personal)
        self.fields["assignment"].choices = [
            ("", "Enter a grade item manually"),
            ("Shared course items", [
                (key, item.title) for key, item in self.assignments.items() if key.startswith("shared:")
            ]),
            ("Personal assignments", [
                (key, item.title) for key, item in self.assignments.items() if key.startswith("personal:")
            ]),
        ]

    def clean(self):
        values = super().clean()
        selected = self.assignments.get(values.get("assignment"))
        if selected:
            if isinstance(selected, PersonalTask):
                self.instance.personal_task = selected
            else:
                self.instance.shared_assignment = selected
            if not values.get("title"):
                values["title"] = selected.title
        elif not values.get("title") and not self.errors.get("title"):
            self.add_error("title", "Enter a title or link an assignment.")
        return values


class WhatIfForm(forms.Form):
    def __init__(self, *args, entries, **kwargs):
        super().__init__(*args, **kwargs)
        for item in entries:
            self.fields[f"score_{item.pk}"] = forms.DecimalField(
                label=f"What-if points for {item.title}", required=False,
                min_value=0, max_digits=8, decimal_places=2,
                widget=forms.NumberInput(attrs={"placeholder": "Saved score"}),
            )
