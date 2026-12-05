from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from academics.models import Course, CourseAssignment, CourseEnrollment, SyllabusImport
from planner.models import PersonalTask

from .models import AssignmentReminderDelivery, DemoAccount, GoogleCalendarConnection, SiteBanner


class ModelAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create_superuser("admin")
        cls.staff = users.create_user("staff", is_staff=True)
        cls.student = users.create_user("student")
        cls.course = Course.objects.create(
            name="Software Engineering", code="CMPE131", section="01", semester="fall", year=2026,
        )
        cls.enrollment = CourseEnrollment.objects.create(user=cls.student, course=cls.course)
        cls.syllabus = SyllabusImport.objects.create(
            course=cls.course, uploaded_by=cls.student, filename="syllabus.pdf", file_hash="sample",
        )
        cls.assignment = CourseAssignment.objects.create(
            course=cls.course, title="Test assignment", source_import=cls.syllabus, fingerprint="sample",
        )
        cls.task = PersonalTask.objects.create(owner=cls.student, title="Private task")
        cls.google = GoogleCalendarConnection.objects.create(
            user=cls.student, google_subject="private-google-subject",
            encrypted_refresh_token="private-refresh-token",
        )
        cls.delivery = AssignmentReminderDelivery.objects.create(user=cls.student, reminder_date="2026-12-01")
        cls.banner = SiteBanner.objects.create(message="Admin banner")
        cls.demo = DemoAccount.objects.create(user=cls.student, password_token="private-password-token")

    def setUp(self):
        self.client.force_login(self.admin)

    def test_control_center_links_and_admin_list_pages(self):
        dashboard = self.client.get(reverse("admin_tools"))
        self.assertContains(dashboard, f'href="{reverse("admin:index")}"')
        self.assertNotContains(dashboard, "Manage Records")
        records = (
            "auth_user", "accounts_profile", "academics_course", "academics_courseenrollment",
            "academics_courseassignment", "academics_syllabusimport", "planner_personaltask",
            "core_googlecalendarconnection", "core_assignmentreminderdelivery", "core_demoaccount",
            "core_featuretoggle", "core_sitebanner", "core_systemsetting",
        )
        for name in records:
            with self.subTest(model=name):
                url = reverse(f"admin:{name}_changelist")
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_course_links_filter_records_and_shared_assignment_remains_editable(self):
        course_url = reverse("admin:academics_course_change", args=[self.course.pk])
        response = self.client.get(course_url)
        url = reverse("admin:academics_courseenrollment_changelist", query={"course__id__exact": self.course.pk})
        self.assertContains(response, url)
        self.assertContains(self.client.get(url), "student")
        edit = reverse("admin:academics_courseassignment_change", args=[self.assignment.pk])
        self.assertContains(self.client.get(edit), "Test assignment")
        response = self.client.post(edit, {"title": "Updated assignment", "item_type": "assignment"})
        self.assertEqual(response.status_code, 302)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.title, "Updated assignment")
        self.assertEqual(self.assignment.source_import_id, self.syllabus.pk)

    def test_private_records_require_superuser_and_credentials_stay_hidden(self):
        records = (
            ("academics_syllabusimport", self.syllabus.pk),
            ("planner_personaltask", self.task.pk),
            ("core_googlecalendarconnection", self.google.pk),
            ("core_demoaccount", self.demo.pk),
            ("core_assignmentreminderdelivery", self.delivery.pk),
        )
        for name, pk in records:
            with self.subTest(model=name):
                url = reverse(f"admin:{name}_change", args=[pk])
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                for secret in ("private-refresh-token", "private-google-subject", "private-password-token"):
                    self.assertNotContains(response, secret)

        self.staff.user_permissions.add(Permission.objects.get(codename="view_personaltask"))
        self.client.force_login(self.staff)
        url = reverse("admin:planner_personaltask_change", args=[self.task.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
