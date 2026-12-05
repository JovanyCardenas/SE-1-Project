from datetime import date
from io import StringIO
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from academics.models import Course, CourseAssignment, CourseEnrollment
from planner.models import PersonalTask

from .google_calendar import CALENDAR_SCOPE, CalendarSyncError, reconcile, sync_google
from .models import FeatureToggle, GoogleCalendarConnection


@override_settings(
    GOOGLE_CALENDAR_CLIENT_ID="test-client",
    GOOGLE_CALENDAR_CLIENT_SECRET="test-secret",
    GOOGLE_CALENDAR_REDIRECT_URI="http://localhost:8000/settings/calendar/google/callback/",
    GOOGLE_CALENDAR_TOKEN_KEY=Fernet.generate_key().decode(),
)
class CalendarExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.user = users.create_user("student")
        outsider = users.create_user("outsider")
        cls.due = date(2027, 1, 31)
        cls.task = PersonalTask.objects.create(
            owner=cls.user, title="Résumé, review; " + "é" * 55,
            due_date=cls.due, notes="Private task notes",
        )
        PersonalTask.objects.create(owner=outsider, title="Someone else's task", due_date=cls.due)
        PersonalTask.objects.create(owner=cls.user, title="Undated task")
        course = Course.objects.create(code="CMPE131", name="Software Engineering", section="01", semester="spring", year=2027)
        CourseEnrollment.objects.create(user=cls.user, course=course)
        CourseAssignment.objects.create(course=course, title="Shared Homework", due_date=cls.due, fingerprint="shared")
        other_course = Course.objects.create(code="CMPE132", name="Other Course", section="01", semester="spring", year=2027)
        CourseAssignment.objects.create(course=other_course, title="Unenrolled Homework", due_date=cls.due, fingerprint="outside")

    def setUp(self):
        self.client.force_login(self.user)
        self.flag = FeatureToggle.objects.get(slug=FeatureToggle.GOOGLE_CALENDAR_SYNC)
        self.flag.is_active = True
        self.flag.save(update_fields=["is_active"])

    @patch("core.google_calendar.request_json")
    def test_disabled_flag_pauses_oauth_and_sync_but_leaves_ics_export(self, request_json):
        self.assertContains(self.client.get(reverse("settings")), "Connect Google Calendar")
        self.flag.is_active = False
        self.flag.save(update_fields=["is_active"])

        self.assertNotContains(self.client.get(reverse("settings")), "Connect Google Calendar")
        self.assertEqual(self.client.post(reverse("google_calendar_connect")).status_code, 403)
        self.assertEqual(self.client.get(reverse("google_calendar_callback")).status_code, 403)
        self.assertEqual(self.client.post(reverse("google_calendar_sync")).status_code, 403)
        self.assertEqual(self.client.get(reverse("calendar_download")).status_code, 200)
        with self.assertRaisesMessage(CalendarSyncError, "sync is turned off"):
            sync_google(self.user.pk)
        output = StringIO()
        call_command("sync_google_calendars", stdout=output)
        self.assertIn("sync is turned off", output.getvalue())
        request_json.assert_not_called()

    def test_ical_download_filters_permissions_and_escapes_calendar_content(self):
        url = reverse("calendar_download")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertTrue(all(len(line) <= 75 for line in response.content.split(b"\r\n")))
        body = response.content.decode().replace("\r\n ", "")
        self.assertIn(r"SUMMARY:Résumé\, review\;", body)
        self.assertIn("SUMMARY:Shared Homework", body)
        self.assertIn("DTSTART;VALUE=DATE:20270131", body)
        self.assertIn("DTEND;VALUE=DATE:20270201", body)
        for excluded in ("Private task notes", "Someone else's task", "Undated task", "Unenrolled Homework"):
            self.assertNotIn(excluded, body)
        self.assertNotContains(self.client.get(url, {"source": "personal"}), "Shared Homework")
        self.assertNotContains(self.client.get(url, {"source": "courses"}), "review")
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    @patch("core.calendar_views.sync_google")
    @patch("core.google_calendar.request_json")
    def test_oauth_validates_state_and_encrypts_tokens(self, request_json, sync):
        connect = self.client.post(reverse("google_calendar_connect"), {"source": "personal"})
        query = parse_qs(urlsplit(connect.url).query)
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["access_type"], ["offline"])
        callback = reverse("google_calendar_callback")
        self.assertEqual(self.client.get(callback, {"state": "wrong", "code": "code"}).status_code, 400)
        request_json.assert_not_called()
        request_json.side_effect = [
            {"refresh_token": "refresh-token", "access_token": "access-token", "scope": CALENDAR_SCOPE},
            {"sub": "google-subject"},
        ]
        result = self.client.get(callback, {"state": query["state"][0], "code": "code"})
        self.assertRedirects(result, reverse("settings"))
        connection = GoogleCalendarConnection.objects.get(user=self.user)
        self.assertEqual(connection.source, "personal")
        self.assertNotIn("refresh-token", connection.encrypted_refresh_token)
        self.assertEqual(self.client.get(callback, {"state": query["state"][0], "code": "code"}).status_code, 400)
        sync.assert_called_once_with(self.user.pk, source=None)

    @patch("core.google_calendar.request_json")
    def test_reconcile_updates_removes_and_inserts_only_managed_events(self, request_json):
        connection = GoogleCalendarConnection.objects.create(
            user=self.user, google_subject="google-subject", encrypted_refresh_token="unused", calendar_id="calendar",
        )
        def tagged(event_id, key):
            return {"id": event_id, "extendedProperties": {"private": {
                "spartanExport": str(connection.export_key), "assignmentKey": key,
            }}}

        request_json.side_effect = [
            {"nextPageToken": "next", "items": [tagged("update-me", f"personal-{self.task.pk}")]},
            {"items": [{"id": "unrelated"}, tagged("delete-me", "personal-999")]},
            {}, {}, {},
        ]
        reconcile(connection, "access")
        requests = request_json.call_args_list
        self.assertIn("pageToken=next", requests[1].args[0])
        self.assertEqual([call.kwargs.get("method") for call in requests[2:]], ["POST", "PATCH", "DELETE"])
        self.assertTrue(requests[3].args[0].endswith("/update-me"))
        self.assertEqual(requests[3].kwargs["data"]["start"], {"date": "2027-01-31"})
        self.assertEqual(requests[2].kwargs["data"]["summary"], "Shared Homework")
        self.assertTrue(requests[4].args[0].endswith("/delete-me"))

    @patch("core.google_calendar.access_token", side_effect=CalendarSyncError("Expired", code="invalid_grant"))
    def test_expired_google_connection_can_be_reconnected(self, _access_token):
        connection = GoogleCalendarConnection.objects.create(
            user=self.user, google_subject="google-subject", encrypted_refresh_token="unused",
        )
        with self.assertRaisesMessage(CalendarSyncError, "Reconnect your account"):
            sync_google(self.user.pk)
        connection.refresh_from_db()
        self.assertTrue(connection.needs_reconnect)
        self.assertIsNone(connection.sync_started_at)



class GoogleCalendarDefaultFlagTests(TestCase):
    def test_sync_defaults_creates_disabled_flag_and_preserves_enabled_flag(self):
        admin = get_user_model().objects.create_superuser("feature-admin")
        self.client.force_login(admin)
        flag = FeatureToggle.objects.get(slug=FeatureToggle.GOOGLE_CALENDAR_SYNC)
        self.assertFalse(flag.is_active)
        flag.delete()

        self.client.post(reverse("admin_tools"), {"action": "seed_default_toggles"})
        flag = FeatureToggle.objects.get(slug=FeatureToggle.GOOGLE_CALENDAR_SYNC)
        self.assertFalse(flag.is_active)

        self.client.post(reverse("feature_toggle"), {"toggle_id": flag.pk})
        self.client.post(reverse("admin_tools"), {"action": "seed_default_toggles"})
        flag.refresh_from_db()
        self.assertTrue(flag.is_active)
