import re
from codecs import getincrementaldecoder
from pathlib import PurePath

from django import forms
from django.core.validators import URLValidator
from django.forms import BaseFormSet, formset_factory
from django.utils import timezone

from .models import Course, CourseAssignment, CourseResource, limit_course_resource_size
from .parser import MAX_BYTES, MAX_CANDIDATES


class AssignmentResourceForm(forms.ModelForm):
    resource_links = forms.CharField(
        required=False, max_length=2500, widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Enter one full http:// or https:// link per line.",
    )

    def clean_resource_links(self):
        validate_url = URLValidator(schemes=["http", "https"])
        links = []
        for line in self.cleaned_data["resource_links"].splitlines():
            link = line.strip()
            if link:
                validate_url(link)
                links.append(link)
        return "\n".join(links)


class CourseAssignmentForm(AssignmentResourceForm):
    class Meta:
        model = CourseAssignment
        fields = ["title", "item_type", "due_date", "notes", "resource_links"]
        widgets = {
            "due_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 5}),
        }


class CourseForm(forms.Form):
    code = forms.CharField(max_length=30, label="Course code", help_text="For example, CMPE 131.")
    name = forms.CharField(max_length=200, label="Course name")
    section = forms.CharField(max_length=20, help_text="Use the section on your registration.")
    semester = forms.ChoiceField(choices=Course.SEMESTERS)
    year = forms.IntegerField(min_value=2000, max_value=2100, initial=lambda: timezone.localdate().year)

    def clean_code(self):
        return re.sub(r"\s+", "", self.cleaned_data["code"]).upper()

    def clean_section(self):
        value = re.sub(r"\s+", "", self.cleaned_data["section"]).upper()
        return str(int(value)) if value.isascii() and value.isdecimal() else value


class UploadForm(forms.Form):
    course = forms.ModelChoiceField(queryset=Course.objects.none())
    date_order = forms.ChoiceField(
        choices=[("MDY", "Month/day (9/15 = September 15)"), ("DMY", "Day/month (15/9 = September 15)")],
        initial="MDY", required=False, label="Numeric date order",
        help_text="Choose the order used in this syllabus. Month names and ISO dates are recognized separately.",
    )
    syllabus = forms.FileField(
        help_text="Text-based PDF, up to 10 MB and 30 pages. Scans require OCR first.",
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,application/pdf"}),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.filter(enrollments__user=user)

    def clean_syllabus(self):
        upload = self.cleaned_data["syllabus"]
        if not upload.name.lower().endswith(".pdf"):
            raise forms.ValidationError("Only PDF files are supported.")
        if upload.size > MAX_BYTES:
            raise forms.ValidationError("Choose a PDF no larger than 10 MB.")
        signature = upload.read(5)
        upload.seek(0)
        if signature != b"%PDF-":
            raise forms.ValidationError("This does not appear to be a valid PDF.")
        return upload


class CandidateForm(forms.Form):
    include = forms.BooleanField(required=False, label="Include this item")
    title = forms.CharField(max_length=200, required=False)
    due_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    keep_undated = forms.BooleanField(required=False, label="Keep date unknown")
    item_type = forms.ChoiceField(choices=CourseAssignment.Kind.choices, required=False, label="Type")

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("include"):
            # Skipped rows need not have valid dates or titles.
            self._errors.clear()
            return cleaned
        for field in ("title", "item_type"):
            if not cleaned.get(field) and field not in self.errors:
                self.add_error(field, "Required for an included item.")
        if not cleaned.get("due_date") and not cleaned.get("keep_undated") and "due_date" not in self.errors:
            self.add_error("due_date", "Required for an included item, unless you select Keep date unknown.")
        if cleaned.get("title"):
            cleaned["title"] = " ".join(cleaned["title"].split())
        return cleaned


class CandidateFormSet(BaseFormSet):
    def clean(self):
        super().clean()
        if self.total_form_count() != len(self.initial) or self.initial_form_count() != len(self.initial):
            raise forms.ValidationError("The review rows changed. Reload this page and try again.")
        if any(self.errors):
            return
        if not any(form.cleaned_data.get("include") for form in self.forms):
            raise forms.ValidationError("Include at least one item, or cancel this import.")


ReviewFormSet = formset_factory(
    CandidateForm, formset=CandidateFormSet, extra=0,
    max_num=MAX_CANDIDATES, absolute_max=MAX_CANDIDATES, validate_max=True,
)


class StudentResourceForm(forms.ModelForm):
    course = forms.ModelChoiceField(queryset=Course.objects.none())
    confirm_public = forms.BooleanField(
        label="I confirm this resource can be shared publicly.",
    )

    class Meta:
        model = CourseResource
        fields = ("course", "title", "description", "url", "file", "confirm_public")
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}
        help_texts = {"file": "PDF, PNG, JPG, or UTF-8 text, up to 25 MB."}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.filter(enrollments__user=user)

    def clean_file(self):
        upload = self.cleaned_data.get("file")
        if not upload:
            return upload
        limit_course_resource_size(upload)
        suffix = PurePath(upload.name).suffix.lower()
        signatures = {
            ".pdf": b"%PDF-",
            ".png": b"\x89PNG\r\n\x1a\n",
            ".jpg": b"\xff\xd8\xff",
            ".jpeg": b"\xff\xd8\xff",
        }
        try:
            if suffix in signatures:
                signature = signatures[suffix]
                if upload.read(len(signature)) == signature:
                    return upload
            elif suffix == ".txt":
                decoder = getincrementaldecoder("utf-8")()
                for chunk in upload.chunks():
                    if "\x00" in decoder.decode(chunk):
                        break
                else:
                    decoder.decode(b"", final=True)
                    return upload
        except UnicodeDecodeError:
            pass
        finally:
            upload.seek(0)
        raise forms.ValidationError("Choose a valid PDF, PNG, JPG, or UTF-8 text file.")
