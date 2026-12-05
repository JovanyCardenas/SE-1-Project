from django.test import TestCase

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse

from planner.models import PersonalTask


class DemoAccountTests(TestCase):
    def setUp(self):
        self.users = get_user_model().objects
        self.admin = self.users.create_superuser("admin")
        self.client.force_login(self.admin)
        self.tools = reverse("admin_tools")

    def test_demo_lifecycle_and_return_to_admin(self):
        self.assertContains(self.client.get(self.tools), "Create Demo")
        self.client.post(self.tools, {"action": "create_demo"})
        self.client.post(self.tools, {"action": "create_demo"})
        demo = self.users.get(username="demo")
        self.assertTrue(demo.has_usable_password())
        self.assertFalse(demo.is_staff)
        self.assertEqual(PersonalTask.objects.filter(owner=demo).count(), 4)
        self.assertContains(self.client.get(self.tools), "Login as Demo")

        response = self.client.post(self.tools, {"action": "login_demo"}, follow=True)
        self.assertRedirects(response, reverse("dashboard"))
        self.assertContains(response, "Submit practice assignment")
        self.assertEqual(response.wsgi_request.user, demo)
        self.assertEqual(self.client.post(self.tools, {"action": "delete_demo"}).status_code, 302)
        self.assertTrue(self.users.filter(pk=demo.pk).exists())

        response = self.client.get(reverse("stop_impersonation"))
        self.assertRedirects(response, self.tools)
        self.client.post(self.tools, {"action": "delete_demo"})
        self.assertFalse(self.users.filter(pk=demo.pk).exists())
        self.assertFalse(PersonalTask.objects.filter(owner_id=demo.pk).exists())

    def test_admin_actions_preserve_an_unmanaged_demo_username(self):
        existing = self.users.create_user("demo")
        for action in ("create_demo", "login_demo", "delete_demo"):
            self.client.post(self.tools, {"action": action})
        response = self.client.get(self.tools)
        self.assertEqual(response.wsgi_request.user, self.admin)
        self.assertTrue(self.users.filter(pk=existing.pk).exists())
        self.assertFalse(PersonalTask.objects.filter(owner=existing).exists())

    def test_demo_password_is_shareable_only_through_admin_and_can_rotate(self):
        self.client.post(self.tools, {"action": "create_demo"})
        response = self.client.get(self.tools)
        password = response.context["demo_password"]
        self.assertContains(response, password)
        self.assertTrue(self.users.get(username="demo").check_password(password))
        self.assertIn("no-store", response.headers["Cache-Control"])

        self.client.post(self.tools, {"action": "reset_demo_password"})
        rotated = self.client.get(self.tools).context["demo_password"]
        demo = self.users.get(username="demo")
        self.assertFalse(demo.check_password(password))
        self.assertTrue(demo.check_password(rotated))

        self.client.logout()
        self.assertTrue(self.client.login(username="demo", password=rotated))
        self.assertNotContains(self.client.get(self.tools, follow=True), rotated)

    def test_management_command_creates_and_deletes_demo(self):
        from io import StringIO

        stdout = StringIO()
        call_command("demo_account", "create", stdout=stdout)
        self.assertTrue(self.users.filter(username="demo").exists())
        call_command("demo_account", "delete", stdout=stdout)
        self.assertFalse(self.users.filter(username="demo").exists())



class SiteBannerTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("banner-admin")
        self.client.force_login(self.admin)
        self.tools = reverse("admin_tools")

    def test_publish_replace_reactivate_and_dismiss_banner(self):
        from django.test import Client

        from .models import SiteBanner

        visitor = Client()
        home = reverse("home")
        for message in ("The first announcement", "A replacement announcement"):
            self.assertRedirects(
                self.client.post(self.tools, {
                    "action": "create_banner", "banner_type": "warning", "message": message,
                }),
                self.tools,
            )
            response = visitor.get(home)
            self.assertContains(response, 'aria-label="Site announcement"')
            self.assertContains(response, message)

        first = SiteBanner.objects.get(message="The first announcement")
        self.assertFalse(first.is_active)
        self.assertNotContains(visitor.get(home), first.message)
        payload = {"action": "toggle_banner", "banner_id": first.pk}
        self.client.post(self.tools, payload)
        self.assertContains(visitor.get(home), first.message)
        self.assertNotContains(visitor.get(home), "A replacement announcement")
        self.client.post(self.tools, payload)
        self.assertNotContains(visitor.get(home), 'aria-label="Site announcement"')

    def test_invalid_banner_shows_form_feedback(self):
        from .models import SiteBanner

        response = self.client.post(self.tools, {
            "action": "create_banner", "banner_type": "warning", "message": " " * 10,
        })
        self.assertFormError(response.context["banner_form"], "message", "This field is required.")
        self.assertFalse(SiteBanner.objects.exists())


class PlannerSettingsTests(TestCase):
    def test_preferences_are_saved_per_account_and_can_be_overridden(self):
        users = get_user_model().objects
        student = users.create_user("settings-student")
        other = users.create_user("other-student")
        self.client.force_login(student)
        settings_url = reverse("settings")
        calendar_url = reverse("calendar")
        self.assertContains(self.client.get(settings_url), 'data-theme="system"')
        self.assertRedirects(
            self.client.post(settings_url, {"theme": "dark", "calendar_view": "week"}),
            settings_url,
        )
        self.assertContains(self.client.get(reverse("profile")), 'data-theme="dark"')
        self.assertEqual(self.client.get(calendar_url).context["view"], "week")
        self.assertEqual(self.client.get(calendar_url, {"view": "schedule"}).context["view"], "schedule")

        self.client.force_login(other)
        self.assertContains(self.client.get(settings_url), 'data-theme="system"')
        self.assertEqual(self.client.get(calendar_url).context["view"], "schedule")

        self.client.force_login(student)
        self.assertRedirects(
            self.client.post(settings_url, {"theme": "light", "calendar_view": "month"}),
            settings_url,
        )
        self.assertContains(self.client.get(reverse("about")), 'data-theme="light"')
        self.assertEqual(self.client.get(calendar_url).context["view"], "month")
