from heapq import merge

from academics.models import CourseAssignment
from planner.models import PersonalTask


def dated_planner_items(user, *, upcoming=False, first_date=None, last_date=None):
    shared = CourseAssignment.objects.filter(course__enrollments__user=user, due_date__isnull=False)
    personal = PersonalTask.objects.filter(owner=user, due_date__isnull=False)
    if upcoming:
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
