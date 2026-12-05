from heapq import merge

from django.db.models import Exists, OuterRef

from academics.models import CourseAssignment
from planner.models import PersonalTask, SharedAssignmentCompletion


def shared_completed_by(user):
    return Exists(SharedAssignmentCompletion.objects.filter(user=user, assignment_id=OuterRef("pk")))


def dated_planner_items(user, *, upcoming=False, remaining=False, include_completion=False, first_date=None, last_date=None):
    shared = CourseAssignment.objects.filter(course__enrollments__user=user, due_date__isnull=False)
    personal = PersonalTask.objects.filter(owner=user, due_date__isnull=False)
    if include_completion:
        shared = shared.annotate(planner_completed=shared_completed_by(user))
    if upcoming or remaining:
        shared = shared.filter(~shared_completed_by(user))
        personal = personal.filter(completed=False)

    sources = []
    for queryset in (shared, personal):
        queryset = queryset.select_related("course").order_by("due_date", "title", "pk")
        if upcoming:
            queryset = queryset.filter(due_date__gte=first_date)[:5]
        elif first_date is not None:
            queryset = queryset.filter(due_date__range=(first_date, last_date))
        sources.append(queryset)

    return merge(*sources, key=lambda item: item.due_date)
