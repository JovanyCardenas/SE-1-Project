from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from academics.models import Course, CourseEnrollment
from .models import PersonalTask

class PersonalTaskTests(TestCase):
    def setUp(self):
        self.a = get_user_model().objects.create_user('alice', password='TestPass!461')
        self.b = get_user_model().objects.create_user('bob', password='TestPass!461')
        self.client.force_login(self.a)
        self.course = Course.objects.create(code='CMPE131', name='SE', section='1', semester='fall', year=2026)
        CourseEnrollment.objects.create(user=self.a, course=self.course)

    def test_create_edit_complete_delete(self):
        self.assertEqual(self.client.post(reverse('planner:task_new'), {'title':'Read chapter 2', 'course':self.course.pk, 'due_date':'2026-12-01', 'notes':'Private'}).status_code,302)
        task=PersonalTask.objects.get()
        url=reverse('planner:task_edit', args=[task.pk])
        self.client.post(url, {'title':'Read chapter 3', 'completed':'on'})
        task.refresh_from_db()
        self.assertTrue(task.completed)
        self.assertEqual(task.title,'Read chapter 3')
        delete=reverse('planner:task_delete', args=[task.pk])
        self.client.get(delete)
        self.assertTrue(PersonalTask.objects.exists())
        self.client.post(delete)
        self.assertFalse(PersonalTask.objects.exists())

    def test_invalid_fields_and_course(self):
        for data in ({'title':''},{'title':'x'*201},{'title':'Test','due_date':'2026-02-30'}, {'title':'Test','notes':'x'*2001}, {'title':'Test','course':'999999'}):
            self.assertEqual(self.client.post(reverse('planner:task_new'),data).status_code,200)
            self.assertFalse(PersonalTask.objects.exists())
        self.client.force_login(self.b)
        self.client.post(reverse('planner:task_new'),{'title':'Test','course':self.course.pk})
        self.assertFalse(PersonalTask.objects.exists())

    def test_ownership_and_html_escaping(self):
        task=PersonalTask.objects.create(owner=self.a,title='<script>alert(1)</script>',notes='Secret')
        self.assertContains(self.client.get(reverse('planner:task_list')), '&lt;script&gt;')
        self.client.force_login(self.b)
        self.assertNotContains(self.client.get(reverse('planner:task_list')), 'Secret')
        for route in ('planner:task_edit','planner:task_delete'):
            url=reverse(route,args=[task.pk])
            self.assertEqual(self.client.get(url).status_code,404)
            self.assertEqual(self.client.post(url,{'title':'Stolen'}).status_code,404)
        self.assertEqual(PersonalTask.objects.get().title,task.title)

    def test_login_and_csrf_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('planner:task_list')).status_code,302)
        client=Client(enforce_csrf_checks=True)
        client.force_login(self.a)
        self.assertEqual(client.post(reverse('planner:task_new'),{'title':'Test'}).status_code,403)

    def test_dated_personal_assignments_appear_in_planner_only_for_owner(self):
        today = timezone.localdate()
        create_url = reverse("planner:task_new")
        title = "Manual assignment visible to its owner"
        response = self.client.post(create_url, {"title": title, "due_date": today.isoformat()})
        self.assertEqual(response.status_code, 302)
        PersonalTask.objects.create(owner=self.a, title="Undated personal task")
        PersonalTask.objects.create(owner=self.a, title="Completed sample task", due_date=today, completed=True)
        calendar = reverse("calendar")
        dashboard = reverse("dashboard")
        calendar_urls = [calendar] + [
            f"{calendar}?view={view}&date={today.isoformat()}" for view in ("week", "month")
        ]

        for url in [dashboard, *calendar_urls]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, title)
                self.assertNotContains(response, "Undated personal task")
                if url == dashboard:
                    self.assertNotContains(response, "Completed sample task")
                else:
                    self.assertContains(response, create_url)
                    self.assertContains(response, "Completed sample task")

        self.client.force_login(self.b)
        for url in [dashboard, *calendar_urls]:
            self.assertNotContains(self.client.get(url), title)

    def test_personal_detail_shows_resources_only_to_owner(self):
        create_url = reverse("planner:task_new")
        payload = {"title": "Reading", "notes": "Read the first chapter"}
        response = self.client.post(create_url, {**payload, "resource_links": "javascript:alert(1)"})
        self.assertFormError(response.context["form"], "resource_links", "Enter a valid URL.")
        resource = "https://example.com/reading"
        self.client.post(create_url, {**payload, "resource_links": resource})
        task = PersonalTask.objects.get()
        detail = reverse("planner:task_detail", args=[task.pk])
        self.assertContains(self.client.get(detail), f'href="{resource}"')
        self.assertContains(self.client.get(detail), "Read the first chapter")
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(detail).status_code, 404)
