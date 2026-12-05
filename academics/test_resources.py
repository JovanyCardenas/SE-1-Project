from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from core.models import FeatureToggle

from .models import Course, CourseEnrollment, CourseResource, CourseResourceFolder


class PublicResourceTests(TestCase):
    def setUp(self):
        self.folder = CourseResourceFolder.objects.create(code="CMPE 131", name="Software Engineering", is_published=True)
        self.hidden = CourseResourceFolder.objects.create(code="CMPE 132", name="Unpublished class")
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        field = CourseResource._meta.get_field("file")
        storage = patch.object(field, "storage", FileSystemStorage(location=folder.name))
        storage.start()
        self.addCleanup(storage.stop)

    def test_anonymous_visitors_can_search_and_view_only_published_resources(self):
        CourseResource.objects.create(
            folder=self.folder, title="Study notes", description="<b>Plain text</b>",
            url="https://example.com/study", is_published=True,
        )
        CourseResource.objects.create(folder=self.folder, title="Private draft", description="Draft")
        index = self.client.get(reverse("resources"), {"q": "cmpe131"})
        self.assertContains(index, self.folder.name)
        self.assertContains(index, "1 resource")
        self.assertNotContains(index, self.hidden.name)

        response = self.client.get(reverse("resource_folder", args=[self.folder.pk]))
        self.assertContains(response, "Study notes")
        self.assertContains(response, "&lt;b&gt;Plain text&lt;/b&gt;")
        self.assertContains(response, 'href="https://example.com/study"')
        self.assertNotContains(response, "Private draft")
        self.assertEqual(self.client.get(reverse("resource_folder", args=[self.hidden.pk])).status_code, 404)

    def test_file_download_obeys_item_folder_and_feature_publication(self):
        item = CourseResource.objects.create(
            folder=self.folder, title="Lecture handout", is_published=True,
            file=SimpleUploadedFile("handout.txt", b"Example handout"),
        )
        url = reverse("resource_download", args=[self.folder.pk, item.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Disposition"], 'attachment; filename="handout.txt"')
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(b"".join(response.streaming_content), b"Example handout")
        self.assertEqual(self.client.get(reverse("resource_download", args=[self.hidden.pk, item.pk])).status_code, 404)

        item.is_published = False
        item.save(update_fields=["is_published"])
        self.assertEqual(self.client.get(url).status_code, 404)
        item.is_published = True
        item.save(update_fields=["is_published"])
        self.folder.is_published = False
        self.folder.save(update_fields=["is_published"])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.folder.is_published = True
        self.folder.save(update_fields=["is_published"])
        FeatureToggle.objects.filter(slug=FeatureToggle.RESOURCE_HUB).update(is_active=False)
        self.assertEqual(self.client.get(reverse("resources")).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_admin_can_publish_links_notes_and_files(self):
        self.client.force_login(get_user_model().objects.create_superuser("resource-admin"))
        url = reverse("admin:academics_courseresource_add")
        fields = {"folder": self.folder.pk, "title": "Resource"}
        response = self.client.post(url, fields)
        self.assertFormError(response.context["adminform"].form, None, "Add a note, a link, or a file.")
        response = self.client.post(url, {**fields, "url": "ftp://example.com/file"})
        self.assertFormError(response.context["adminform"].form, "url", "Enter a valid URL.")
        response = self.client.post(url, {
            **fields, "url": "https://example.com/file", "description": "A note",
            "file": SimpleUploadedFile("reading.txt", b"Study notes"), "is_published": "on",
        })
        self.assertEqual(response.status_code, 302)
        item = CourseResource.objects.get(title="Resource")
        self.assertTrue(item.is_published)
        self.assertTrue(item.file.name.endswith("/reading.txt"))


    def test_students_post_only_for_enrolled_courses_and_visitors_can_find_the_author(self):
        student = get_user_model().objects.create_user("resource-poster", email="private@example.com")
        enrolled = Course.objects.create(
            code="CMPE131", name=self.folder.name, section="01", semester="fall", year=2026,
        )
        outside = Course.objects.create(
            code="CMPE140", name="Unenrolled course", section="01", semester="fall", year=2026,
        )
        CourseEnrollment.objects.create(user=student, course=enrolled)
        url = reverse("resource_create")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(student)

        payload = {
            "title": "Final review", "description": "Practice questions",
            "confirm_public": "on", "author": 9999, "folder": self.hidden.pk,
        }
        response = self.client.post(url, {**payload, "course": outside.pk})
        self.assertEqual(response.status_code, 200)
        self.assertIn("course", response.context["form"].errors)
        self.assertFalse(CourseResource.objects.exists())
        response = self.client.post(url, {
            **payload, "course": enrolled.pk,
            "file": SimpleUploadedFile("review.png", b"Not an image."),
        })
        self.assertFormError(response.context["form"], "file", "Choose a valid PDF, PNG, JPG, or UTF-8 text file.")
        response = self.client.post(url, {
            **payload, "course": enrolled.pk,
            "file": SimpleUploadedFile("review.pdf", b"%PDF-1.7\\nStudy material"),
        })
        item = CourseResource.objects.get(title="Final review")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(item.author, student)
        self.assertEqual(item.folder, self.folder)
        self.assertTrue(item.is_published)

        self.client.logout()
        for search in ("Final review", "Practice questions", "resource-poster"):
            result = self.client.get(reverse("resources"), {"q": search})
            self.assertContains(result, "Final review")
            self.assertContains(result, "Posted by resource-poster")
            self.assertNotContains(result, "private@example.com")
        self.assertContains(self.client.get(reverse("resource_folder", args=[self.folder.pk])), "Posted by resource-poster")

    def test_first_student_post_creates_folder_but_does_not_republish_hidden_folder(self):
        student = get_user_model().objects.create_user("student")
        self.client.force_login(student)
        url = reverse("resource_create")
        for code in ("CMPE 132", "CMPE 155"):
            course = Course.objects.create(
                code=code.replace(" ", ""), name=f"{code} class", section="01", semester="fall", year=2026,
            )
            CourseEnrollment.objects.create(user=student, course=course)
            response = self.client.post(url, {
                "course": course.pk, "title": "Study plan", "description": "Review chapter one.",
                "confirm_public": "on",
            })
            if code == self.hidden.code:
                self.assertContains(response, "Posting is unavailable")
                self.assertFalse(CourseResource.objects.filter(folder=self.hidden).exists())
            else:
                self.assertEqual(response.status_code, 302)
                self.assertTrue(CourseResourceFolder.objects.filter(code="CMPE155", is_published=True).exists())
