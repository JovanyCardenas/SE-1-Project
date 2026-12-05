from collections import defaultdict
from datetime import date

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from core.calendar_items import dated_planner_items

from .models import PersonalTask, SharedAssignmentEstimate


def duration_label(minutes):
    hours, remainder = divmod(minutes, 60)
    if not hours:
        return f"{remainder}m"
    return f"{hours}h {remainder}m" if remainder else f"{hours}h"


def weekly_remaining_work(user, selected):
    start = selected.toordinal() - selected.weekday()
    end = min(start + 6, date.max.toordinal())
    first, last = date.fromordinal(start), date.fromordinal(end)
    shared = dict(SharedAssignmentEstimate.objects.filter(
        user=user, assignment__due_date__range=(first, last),
    ).values_list("assignment_id", "minutes"))

    grouped = defaultdict(list)
    week_minutes = 0
    unestimated = 0
    for item in dated_planner_items(user, remaining=True, first_date=first, last_date=last):
        personal = isinstance(item, PersonalTask)
        minutes = item.estimated_minutes if personal else shared.get(item.pk)
        grouped[item.due_date].append({
            "item": item, "personal": personal, "minutes": minutes,
            "duration": duration_label(minutes) if minutes is not None else None,
        })
        if minutes is None:
            unestimated += 1
        else:
            week_minutes += minutes

    days = []
    for ordinal in range(start, end + 1):
        day = date.fromordinal(ordinal)
        rows = grouped[day]
        days.append({
            "date": day, "rows": rows,
            "total": duration_label(sum(row["minutes"] or 0 for row in rows)),
        })
    return {
        "days": days, "first": first, "last": last,
        "previous": date.fromordinal(start - 7) if start > 7 else None,
        "following": date.fromordinal(start + 7) if start + 7 <= date.max.toordinal() else None,
        "total": duration_label(week_minutes), "unestimated": unestimated,
        "remaining_count": sum(len(day["rows"]) for day in days),
    }


@login_required
@never_cache
@require_safe
def weekly_workload(request):
    try:
        selected = date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        selected = timezone.localdate()
    return render(request, "planner/workload.html", weekly_remaining_work(request.user, selected))
