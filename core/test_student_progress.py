from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import Course, CourseAssignment, CourseEnrollment, CourseResource, CourseResourceBookmark, CourseResourceFolder
from planner.models import PersonalTask, SharedAssignmentCompletion, SharedAssignmentEstimate

from .assignment_reminders import reminders_for


class StudentProgressTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.student = users.create_user("progress-student")
        cls.classmate = users.create_user("progress-classmate")
        cls.outsider = users.create_user("progress-outsider")
        cls.course = Course.objects.create(
            code="CMPE131", name="Software Engineering", section="01", semester="spring", year=2027,
        )
        CourseEnrollment.objects.create(course=cls.course, user=cls.student)
        CourseEnrollment.objects.create(course=cls.course, user=cls.classmate)
        cls.today = timezone.localdate()
        cls.item = CourseAssignment.objects.create(
            course=cls.course, title="Shared project", due_date=cls.today, fingerprint="shared-project",
        )
        SharedAssignmentEstimate.objects.create(user=cls.student, assignment=cls.item, minutes=95)
        cls.resource_folder = CourseResourceFolder.objects.create(code="CMPE 131", name="Notes", is_published=True)
        cls.resource = CourseResource.objects.create(
            folder=cls.resource_folder, title="A bookmarkable guide", description="Study notes", is_published=True,
        )

    def setUp(self):
        self.client.force_login(self.student)

    def test_shared_completion_is_private_and_updates_workload_and_reminders(self):
        endpoint = reverse("academics:assignment_completion", args=[self.item.pk])
        dashboard = reverse("dashboard")
        detail = reverse("academics:assignment_detail", args=[self.item.pk])
        profile = self.student.profile
        profile.reminder_days = [0]
        self.assertEqual(len(reminders_for(profile, self.today)), 1)
        before = self.client.get(dashboard)
        self.assertContains(before, self.item.title)
        self.assertEqual(before.context["week"]["total"], "1h 35m")

        self.assertEqual(self.client.get(endpoint).status_code, 405)
        for _ in range(2):
            self.assertRedirects(self.client.post(endpoint, {"action": "complete", "return_to": "dashboard"}), dashboard)
        self.assertEqual(SharedAssignmentCompletion.objects.count(), 1)
        after = self.client.get(dashboard)
        self.assertNotContains(after, self.item.title)
        self.assertEqual(after.context["week"]["remaining_count"], 0)
        self.assertEqual(reminders_for(profile, self.today), [])
        self.assertContains(self.client.get(detail), "Reopen")
        response = self.client.get(reverse("calendar"), {"view": "schedule"})
        self.assertContains(response, self.item.title)
        self.assertContains(response, "Completed")

        self.client.force_login(self.classmate)
        self.assertContains(self.client.get(dashboard), self.item.title)
        self.assertNotContains(self.client.get(detail), "Reopen")
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(endpoint, {"action": "complete"}).status_code, 404)
        self.client.force_login(self.student)
        self.assertRedirects(self.client.post(endpoint, {"action": "reopen"}), detail)
        self.assertEqual(len(reminders_for(profile, self.today)), 1)

    def test_personal_completion_controls_use_existing_state_and_require_owner(self):
        task = PersonalTask.objects.create(owner=self.student, title="Personal task", due_date=self.today)
        endpoint = reverse("planner:task_completion", args=[task.pk])
        listing = reverse("planner:task_list")
        self.assertRedirects(self.client.post(endpoint, {"action": "complete", "return_to": "personal_list"}), listing)
        task.refresh_from_db()
        self.assertTrue(task.completed)
        self.client.force_login(self.classmate)
        self.assertEqual(self.client.post(endpoint, {"action": "reopen"}).status_code, 404)
        self.client.force_login(self.student)
        detail = reverse("planner:task_detail", args=[task.pk])
        self.assertRedirects(self.client.post(endpoint, {"action": "reopen"}), detail)
        task.refresh_from_db()
        self.assertFalse(task.completed)

    def test_bookmarks_are_idempotent_private_and_hidden_when_resources_are_unpublished(self):
        endpoint = reverse("resource_bookmark", args=[self.resource_folder.pk, self.resource.pk])
        saved_url = reverse("resource_bookmarks")
        dashboard = reverse("dashboard")
        self.client.logout()
        self.assertEqual(self.client.post(endpoint, {"action": "save"}).status_code, 302)
        self.assertFalse(CourseResourceBookmark.objects.exists())

        self.client.force_login(self.student)
        for _ in range(2):
            self.assertEqual(self.client.post(endpoint, {"action": "save"}).status_code, 302)
        self.assertEqual(CourseResourceBookmark.objects.count(), 1)
        self.assertContains(self.client.get(saved_url), self.resource.title)
        self.assertContains(self.client.get(dashboard), self.resource.title)

        self.client.force_login(self.classmate)
        self.assertNotContains(self.client.get(saved_url), self.resource.title)
        self.assertNotContains(self.client.get(dashboard), self.resource.title)

        self.client.force_login(self.student)
        self.resource_folder.is_published = False
        self.resource_folder.save(update_fields=["is_published"])
        self.assertNotContains(self.client.get(saved_url), self.resource.title)
        self.assertNotContains(self.client.get(dashboard), self.resource.title)
        self.assertEqual(self.client.post(endpoint, {"action": "save"}).status_code, 404)
        self.resource_folder.is_published = True
        self.resource_folder.save(update_fields=["is_published"])
        self.assertRedirects(self.client.post(endpoint, {"action": "remove", "return_to": "bookmarks"}), saved_url)
        self.assertFalse(CourseResourceBookmark.objects.exists())
