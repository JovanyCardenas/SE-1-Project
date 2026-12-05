from datetime import timedelta
from smtplib import SMTPException

from django.core.mail import EmailMessage
from django.db import IntegrityError, transaction

from accounts.models import Profile
from planner.models import PersonalTask

from .calendar_items import dated_planner_items
from .models import AssignmentReminderDelivery


class ReminderSendError(Exception):
    pass


def reminders_for(profile, today):
    dates = {today + timedelta(days=day): day for day in profile.reminder_days}
    if not dates:
        return []
    matches = []
    for item in dated_planner_items(profile.user, first_date=min(dates), last_date=max(dates)):
        if item.due_date not in dates:
            continue
        personal = isinstance(item, PersonalTask)
        if personal:
            if item.completed or profile.reminder_source == Profile.ReminderSource.COURSES:
                continue
        elif profile.reminder_source == Profile.ReminderSource.PERSONAL:
            continue
        matches.append((dates[item.due_date], item))
    return matches


def send_reminder(profile, today, matches):
    try:
        with transaction.atomic():
            delivery = AssignmentReminderDelivery.objects.create(user=profile.user, reminder_date=today)
    except IntegrityError:
        if AssignmentReminderDelivery.objects.filter(user=profile.user, reminder_date=today).exists():
            return False
        raise

    lines = ["Upcoming assignments in Spartan Planner", ""]
    for days, item in matches:
        timing = "Today" if days == 0 else "In 1 day" if days == 1 else f"In {days} days"
        title = " ".join(item.title.split())
        course = f" ({item.course.code})" if item.course else ""
        lines.append(f"- {timing} ({item.due_date.isoformat()}): {title}{course}")
    lines.extend(["", "Manage these reminders in Spartan Planner > Settings > Email Reminders."])

    try:
        sent = EmailMessage(
            subject="Spartan Planner assignment reminders",
            body="\n".join(lines),
            to=[profile.user.email],
        ).send()
    except (SMTPException, OSError) as exc:
        delivery.delete()
        raise ReminderSendError("The mail server could not send the reminder.") from exc
    if not sent:
        delivery.delete()
        raise ReminderSendError("The mail server did not accept the reminder.")
    return True
