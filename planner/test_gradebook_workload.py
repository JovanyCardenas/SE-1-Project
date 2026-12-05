from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from academics.models import Course, CourseAssignment, CourseEnrollment

from .models import GradeCategory, GradeEntry, PersonalTask, SharedAssignmentEstimate


class GradebookWorkloadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.student = users.create_user("student")
        cls.classmate = users.create_user("classmate")
        cls.outsider = users.create_user("outsider")
        cls.course = Course.objects.create(
            code="CMPE131", name="Software Engineering", section="01", semester="spring", year=2027,
        )
        cls.enrollment = CourseEnrollment.objects.create(user=cls.student, course=cls.course)
        cls.classmate_enrollment = CourseEnrollment.objects.create(user=cls.classmate, course=cls.course)
        cls.monday = date(2027, 2, 1)
        cls.assignment = CourseAssignment.objects.create(
            course=cls.course, title="Shared homework", due_date=cls.monday, fingerprint="homework",
        )

    def setUp(self):
        self.client.force_login(self.student)

    def test_workload_totals_use_private_estimates_and_exclude_completed_and_outside_week(self):
        task_create = reverse("planner:task_new")
        result = self.client.post(task_create, {
            "title": "Personal reading", "due_date": "2027-02-03", "estimated_minutes": 60,
        })
        self.assertEqual(result.status_code, 302)
        self.assertEqual(PersonalTask.objects.get(title="Personal reading").estimated_minutes, 60)
        PersonalTask.objects.create(
            owner=self.student, title="Completed work", due_date=self.monday, estimated_minutes=120, completed=True,
        )
        PersonalTask.objects.create(
            owner=self.student, title="Next week", due_date=self.monday + timedelta(days=7), estimated_minutes=400,
        )
        PersonalTask.objects.create(owner=self.student, title="Unestimated", due_date=self.monday)

        detail = reverse("academics:assignment_detail", args=[self.assignment.pk])
        self.assertRedirects(self.client.post(detail, {"estimated_minutes": 90}), detail)
        workload = reverse("planner:workload")
        response = self.client.get(workload, {"date": "2027-02-04"})
        self.assertEqual(response.context["total"], "2h 30m")
        self.assertEqual(response.context["unestimated"], 1)
        self.assertContains(response, "Shared homework")
        self.assertNotContains(response, "Completed work")

        self.client.force_login(self.classmate)
        response = self.client.get(workload, {"date": "2027-02-04"})
        self.assertEqual(response.context["total"], "0m")
        self.assertNotContains(response, "Personal reading")
        self.assertIsNone(self.client.get(detail).context["estimate_form"].initial["estimated_minutes"])
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(detail, {"estimated_minutes": 1}).status_code, 404)
        self.assertEqual(SharedAssignmentEstimate.objects.get().minutes, 90)

    def test_gradebook_uses_weights_and_what_if_does_not_change_saved_scores(self):
        categories = reverse("planner:grade_category_add", args=[self.course.pk])
        gradebook = reverse("planner:gradebook", args=[self.course.pk])
        self.assertRedirects(self.client.post(categories, {"name": "Homework", "weight": 40}), gradebook)
        self.assertRedirects(self.client.post(categories, {"name": "Exams", "weight": 60}), gradebook)
        homework = self.enrollment.grade_categories.get(name="Homework")
        exams = self.enrollment.grade_categories.get(name="Exams")

        add = reverse("planner:grade_entry_add", args=[self.course.pk])
        self.assertRedirects(self.client.post(add, {
            "category": homework.pk, "assignment": f"shared:{self.assignment.pk}", "points_possible": 10, "score": 8,
        }), gradebook)
        self.assertRedirects(self.client.post(add, {
            "category": exams.pk, "title": "Final exam", "points_possible": 50,
        }), gradebook)
        grade = self.enrollment.grade_entries.get(shared_assignment=self.assignment)
        exam = self.enrollment.grade_entries.get(title="Final exam")

        response = self.client.get(gradebook)
        self.assertEqual(response.context["actual"]["percentage"], Decimal("80"))
        self.assertContains(response, "Ungraded")
        response = self.client.post(gradebook, {f"score_{exam.pk}": 45})
        self.assertEqual(response.context["actual"]["percentage"], Decimal("80"))
        self.assertEqual(response.context["hypothetical"]["percentage"], Decimal("86"))
        self.assertContains(response, "86.00%")
        response = self.client.post(gradebook, {f"score_{exam.pk}": 0, f"score_{grade.pk}": 10})
        self.assertEqual(response.context["hypothetical"]["percentage"], Decimal("40"))
        exam.refresh_from_db()
        grade.refresh_from_db()
        self.assertIsNone(exam.score)
        self.assertEqual(grade.score, Decimal("8"))
        self.assertContains(self.client.get(reverse("planner:gradebooks")), "Current grade 80.00%")

    def test_gradebook_rejects_other_students_items_and_private_categories(self):
        category = GradeCategory.objects.create(enrollment=self.enrollment, name="Private category", weight=100)
        entry = GradeEntry.objects.create(
            enrollment=self.enrollment, category=category, title="My grade", points_possible=20, score=13,
        )
        task = PersonalTask.objects.create(owner=self.classmate, course=self.course, title="Other task")
        add = reverse("planner:grade_entry_add", args=[self.course.pk])
        response = self.client.post(add, {
            "assignment": f"personal:{task.pk}", "category": category.pk, "points_possible": 10, "score": 8,
        })
        self.assertIn("assignment", response.context["form"].errors)

        self.client.force_login(self.classmate)
        gradebook = reverse("planner:gradebook", args=[self.course.pk])
        self.assertNotContains(self.client.get(gradebook), "Private category")
        edit = reverse("planner:grade_entry_edit", args=[self.course.pk, entry.pk])
        self.assertEqual(self.client.get(edit).status_code, 404)
        response = self.client.post(add, {
            "category": category.pk, "title": "Injected grade", "points_possible": 10, "score": 8,
        })
        self.assertIn("category", response.context["form"].errors)

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(gradebook).status_code, 404)

    def test_grade_items_can_move_between_categories_and_be_deleted(self):
        original = GradeCategory.objects.create(enrollment=self.enrollment, name="Old rubric", weight=40)
        replacement = GradeCategory.objects.create(enrollment=self.enrollment, name="New rubric", weight=60)
        item = GradeEntry.objects.create(
            enrollment=self.enrollment, category=original, title="My test", points_possible=20, score=13,
        )
        original_edit = reverse("planner:grade_category_edit", args=[self.course.pk, original.pk])
        self.assertRedirects(self.client.post(original_edit, {"action": "delete"}), original_edit)
        entry_edit = reverse("planner:grade_entry_edit", args=[self.course.pk, item.pk])
        gradebook = reverse("planner:gradebook", args=[self.course.pk])
        self.assertRedirects(self.client.post(entry_edit, {
            "title": item.title, "category": replacement.pk, "points_possible": 20, "score": 13,
        }), gradebook)
        item.refresh_from_db()
        self.assertEqual(item.category, replacement)
        self.assertRedirects(self.client.post(original_edit, {"action": "delete"}), gradebook)
        self.assertRedirects(self.client.post(entry_edit, {"action": "delete"}), gradebook)
        self.assertFalse(GradeEntry.objects.exists())
