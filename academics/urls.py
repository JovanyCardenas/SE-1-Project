from django.urls import path

from . import views

app_name = "academics"
urlpatterns = [
    path("courses/add/", views.course_add, name="course_add"),
    path("courses/<int:pk>/", views.course_detail, name="course_detail"),
    path("assignments/<int:pk>/", views.assignment_detail, name="assignment_detail"),
    path("assignments/<int:pk>/completion/", views.assignment_completion, name="assignment_completion"),
    path("assignments/<int:pk>/edit/", views.assignment_edit, name="assignment_edit"),
    path("syllabus/<uuid:pk>/review/", views.syllabus_review, name="syllabus_review"),
    path("syllabus/<uuid:pk>/report/", views.syllabus_report, name="syllabus_report"),
]
