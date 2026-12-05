from datetime import timedelta
from io import StringIO
from smtplib import SMTPException
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from academics.models import Course, CourseAssignment, CourseEnrollment
from planner.models import PersonalTask

from .models import AssignmentReminderDelivery


@override_settings(EMAIL_REMINDERS_ENABLED=True)
class AssignmentReminderTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.user = users.create_user("student", email="student@example.com")
        self.other = users.create_user("other", email="other@example.com")
        self.client.force_login(self.user)
        self.today = timezone.localdate()

    def configure(self, source="all", days=(1, 2)):
        url = reverse("settings")
        self.assertRedirects(self.client.post(url, {
            "action": "email_reminders", "email_reminders_enabled": "on",
            "reminder_source": source, "reminder_days": days,
        }), f"{url}#email-reminders", fetch_redirect_response=False)

    def run_job(self, **kwargs):
        out = StringIO()
        call_command("send_assignment_reminders", stdout=out, **kwargs)
        return out.getvalue()

    def test_opt_in_digests_include_only_matching_assignments_and_send_once(self):
        tomorrow = self.today + timedelta(days=1)
        next_day = self.today + timedelta(days=2)
        PersonalTask.objects.create(owner=self.user, title="Personal homework", due_date=tomorrow)
        PersonalTask.objects.create(owner=self.user, title="Finished task", due_date=tomorrow, completed=True)
        PersonalTask.objects.create(owner=self.user, title="Due later", due_date=next_day + timedelta(days=1))
        PersonalTask.objects.create(owner=self.other, title="Other student's task", due_date=tomorrow)
        course = Course.objects.create(code="CMPE131", name="Software Engineering", section="01", semester="fall", year=2026)
        CourseEnrollment.objects.create(course=course, user=self.user)
        CourseEnrollment.objects.create(course=course, user=self.other)
        CourseAssignment.objects.create(course=course, title="Shared quiz", due_date=next_day, fingerprint="quiz")

        self.assertIn("Sent 0", self.run_job())
        self.configure()
        self.assertIn("Would send 1", self.run_job(dry_run=True))
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn("Sent 1", self.run_job())
        self.assertIn("Sent 0", self.run_job())
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["student@example.com"])
        self.assertIn("Personal homework", message.body)
        self.assertIn("Shared quiz", message.body)
        for excluded in ("Finished task", "Other student's task", "Due later"):
            self.assertNotIn(excluded, message.body)

    def test_source_filter_and_failed_smtp_can_be_retried(self):
        self.configure(source="personal", days=(0,))
        course = Course.objects.create(code="CMPE131", name="Software Engineering", section="01", semester="fall", year=2026)
        CourseEnrollment.objects.create(course=course, user=self.user)
        CourseAssignment.objects.create(course=course, title="Shared only", due_date=self.today, fingerprint="shared")
        self.assertIn("Sent 0", self.run_job())
        PersonalTask.objects.create(owner=self.user, title="My task", due_date=self.today)
        with patch("core.assignment_reminders.EmailMessage.send", side_effect=SMTPException):
            with self.assertRaises(CommandError):
                self.run_job(stderr=StringIO())
        self.assertFalse(AssignmentReminderDelivery.objects.exists())
        self.assertIn("Sent 1", self.run_job())
        self.assertIn("My task", mail.outbox[0].body)
        self.assertNotIn("Shared only", mail.outbox[0].body)

    def test_setting_validation_and_opt_out(self):
        url = reverse("settings")
        response = self.client.post(url, {
            "action": "email_reminders", "email_reminders_enabled": "on", "reminder_source": "personal",
        })
        self.assertFormError(response.context["reminder_form"], "reminder_days", "Choose at least one reminder time.")
        self.configure()
        self.client.post(url, {"action": "email_reminders", "reminder_source": "all", "reminder_days": ["1"]})
        self.user.profile.refresh_from_db()
        self.assertFalse(self.user.profile.email_reminders_enabled)
