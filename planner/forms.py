from django import forms
from academics.forms import AssignmentResourceForm
from academics.models import Course
from .models import PersonalTask


class PersonalTaskForm(AssignmentResourceForm):
    class Meta:
        model = PersonalTask
        fields = ["title", "course", "due_date", "estimated_minutes", "completed", "notes", "resource_links"]
        labels = {"estimated_minutes": "Estimated time (minutes)"}
        help_texts = {"estimated_minutes": "This estimate is private and appears in your weekly workload."}
        widgets = {
            "due_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 5}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.filter(enrollments__user=user)


class SharedEstimateForm(forms.Form):
    estimated_minutes = forms.IntegerField(
        label="Estimated time (minutes)", required=False, min_value=1, max_value=10080,
        help_text="Only you can see this estimate. Clear the field to remove it.",
    )
