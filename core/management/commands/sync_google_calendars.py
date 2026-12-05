from django.core.management.base import BaseCommand, CommandError

from core.google_calendar import (
    CalendarSyncError, available_connections, google_configured, google_sync_enabled, sync_google,
)


class Command(BaseCommand):
    help = "Export current Spartan Planner assignments to connected Google calendars."

    def handle(self, *args, **options):
        if not google_sync_enabled():
            self.stdout.write("Google Calendar sync is turned off.")
            return
        if not google_configured():
            raise CommandError("Google Calendar is not configured.")
        user_ids = list(available_connections().filter(
            user__is_active=True, needs_reconnect=False,
        ).values_list("user_id", flat=True))
        failures = 0
        for user_id in user_ids:
            try:
                sync_google(user_id)
            except CalendarSyncError as exc:
                self.stderr.write(f"Planner user {user_id}: {exc}")
                failures += 1
        self.stdout.write(f"Synced {len(user_ids) - failures} Google calendar(s).")
        if failures:
            raise CommandError(f"{failures} Google calendar(s) could not be synced.")
