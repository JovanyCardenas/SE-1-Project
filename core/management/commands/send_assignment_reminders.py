from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import Profile
from core.assignment_reminders import ReminderSendError, reminders_for, send_reminder
from core.models import AssignmentReminderDelivery


class Command(BaseCommand):
    help = "Send opted-in assignment reminder digests for the current planner date."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Count eligible reminders without sending email.")

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        if not dry_run and not settings.EMAIL_REMINDERS_ENABLED:
            raise CommandError("Assignment reminder delivery is disabled in the server settings.")
        today = timezone.localdate()
        profiles = Profile.objects.filter(
            email_reminders_enabled=True, user__is_active=True, user__demoaccount__isnull=True,
        ).exclude(user__email="").exclude(
            user_id__in=AssignmentReminderDelivery.objects.filter(reminder_date=today).values("user_id"),
        ).select_related("user")

        total = failures = 0
        for profile in profiles.iterator():
            matches = reminders_for(profile, today)
            if not matches:
                continue
            if dry_run:
                total += 1
                continue
            try:
                total += send_reminder(profile, today, matches)
            except ReminderSendError as exc:
                self.stderr.write(f"Planner user {profile.user_id}: {exc}")
                failures += 1
        self.stdout.write(f"{'Would send' if dry_run else 'Sent'} {total} assignment reminder email(s).")
        if failures:
            raise CommandError(f"{failures} reminder email(s) could not be sent.")
