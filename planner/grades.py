from collections import defaultdict
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models.deletion import RestrictedError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from academics.models import CourseEnrollment

from .grade_forms import GradeCategoryForm, GradeEntryForm, WhatIfForm
from .models import GradeCategory, GradeEntry


def calculate_grades(categories, entries, overrides=None):
    overrides = overrides or {}
    earned = defaultdict(Decimal)
    possible = defaultdict(Decimal)
    for entry in entries:
        score = overrides.get(entry.pk, entry.score)
        if score is not None:
            earned[entry.category_id] += score
            possible[entry.category_id] += entry.points_possible

    percentages = {}
    weighted_score = Decimal(0)
    graded_weight = Decimal(0)
    for category in categories:
        if possible[category.pk]:
            ratio = earned[category.pk] / possible[category.pk]
            percentages[category.pk] = ratio * 100
            weighted_score += ratio * category.weight
            graded_weight += category.weight
    return {
        "category_percentages": percentages,
        "percentage": weighted_score * 100 / graded_weight if graded_weight else None,
        "graded_weight": graded_weight,
    }


def get_enrollment(request, course_id):
    return get_object_or_404(
        CourseEnrollment.objects.select_related("course"), user=request.user, course_id=course_id,
    )


@login_required
@never_cache
@require_safe
def gradebooks(request):
    enrollments = CourseEnrollment.objects.filter(user=request.user).select_related("course").order_by(
        "-course__year", "course__semester", "course__code", "course__section",
    )
    books = [
        {"course": row.course, "percentage": calculate_grades(row.grade_categories.all(), row.grade_entries.all())["percentage"]}
        for row in enrollments.prefetch_related("grade_categories", "grade_entries")
    ]
    return render(request, "planner/gradebooks.html", {"books": books})


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def gradebook(request, course_id):
    enrollment = get_enrollment(request, course_id)
    categories = list(enrollment.grade_categories.all())
    entries = list(enrollment.grade_entries.all())
    form = WhatIfForm(request.POST if request.method == "POST" else None, entries=entries)
    actual = calculate_grades(categories, entries)
    hypothetical = None
    if form.is_bound and form.is_valid():
        overrides = {
            item.pk: form.cleaned_data[f"score_{item.pk}"]
            for item in entries if form.cleaned_data[f"score_{item.pk}"] is not None
        }
        if overrides:
            hypothetical = calculate_grades(categories, entries, overrides)

    entries_by_category = defaultdict(list)
    for item in entries:
        entries_by_category[item.category_id].append({"item": item, "input": form[f"score_{item.pk}"]})
    return render(request, "planner/gradebook.html", {
        "course": enrollment.course,
        "groups": [{
            "category": category,
            "rows": entries_by_category[category.pk],
            "actual": actual["category_percentages"].get(category.pk),
            "hypothetical": hypothetical["category_percentages"].get(category.pk) if hypothetical else None,
        } for category in categories],
        "entries": entries, "actual": actual, "hypothetical": hypothetical,
        "rubric_weight": sum(category.weight for category in categories),
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def category_edit(request, course_id, pk=None):
    enrollment = get_enrollment(request, course_id)
    category = get_object_or_404(enrollment.grade_categories, pk=pk) if pk else GradeCategory(enrollment=enrollment)
    if pk and request.method == "POST" and request.POST.get("action") == "delete":
        try:
            category.delete()
        except RestrictedError:
            messages.error(request, "Move or delete this category's grade items before removing it.")
            return redirect("planner:grade_category_edit", course_id=course_id, pk=pk)
        else:
            return redirect("planner:gradebook", course_id=course_id)

    form = GradeCategoryForm(request.POST if request.method == "POST" else None, instance=category)
    if request.method == "POST" and request.POST.get("action") != "delete" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error("name", "A category with this name already exists.")
        else:
            return redirect("planner:gradebook", course_id=course_id)
    return render(request, "planner/gradebook_form.html", {
        "form": form, "course": enrollment.course, "record": category, "kind": "Category",
    })


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def entry_edit(request, course_id, pk=None):
    enrollment = get_enrollment(request, course_id)
    entry = get_object_or_404(enrollment.grade_entries, pk=pk) if pk else GradeEntry(enrollment=enrollment)
    if pk and request.method == "POST" and request.POST.get("action") == "delete":
        entry.delete()
        return redirect("planner:gradebook", course_id=course_id)

    if not pk and request.method == "GET" and not enrollment.grade_categories.exists():
        messages.info(request, "Add a category before creating a grade item.")
        return redirect("planner:grade_category_add", course_id=course_id)
    form = GradeEntryForm(request.POST if request.method == "POST" else None, instance=entry)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error(None, "This assignment already has a grade item in this course.")
        else:
            return redirect("planner:gradebook", course_id=course_id)
    return render(request, "planner/gradebook_form.html", {
        "form": form, "course": enrollment.course, "record": entry, "kind": "Grade Item",
    })
