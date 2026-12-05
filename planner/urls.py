from django.urls import path
from . import grades, views, workload

app_name = "planner"
urlpatterns = [
    path("workload/", workload.weekly_workload, name="workload"),
    path("grades/", grades.gradebooks, name="gradebooks"),
    path("grades/<int:course_id>/", grades.gradebook, name="gradebook"),
    path("grades/<int:course_id>/categories/new/", grades.category_edit, name="grade_category_add"),
    path("grades/<int:course_id>/categories/<int:pk>/", grades.category_edit, name="grade_category_edit"),
    path("grades/<int:course_id>/items/new/", grades.entry_edit, name="grade_entry_add"),
    path("grades/<int:course_id>/items/<int:pk>/", grades.entry_edit, name="grade_entry_edit"),
    path("tasks/", views.task_list, name="task_list"),
    path("tasks/new/", views.task_edit, name="task_new"),
    path("tasks/<int:pk>/", views.task_detail, name="task_detail"),
    path("tasks/<int:pk>/completion/", views.task_completion, name="task_completion"),
    path("tasks/<int:pk>/edit/", views.task_edit, name="task_edit"),
    path("tasks/<int:pk>/delete/", views.task_delete, name="task_delete"),
]
