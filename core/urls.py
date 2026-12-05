from django.urls import path
from .views import *
from . import calendar_views
from academics import resource_views
from academics.views import upload_syllabus

urlpatterns = [
    path("", home, name="home"),
    path("coming-soon/", coming_soon, name="coming_soon"),
    path("dashboard/", dashboard, name="dashboard"),

    path("calendar/", calendar_view, name="calendar"),
    path("courses/", course_list, name="course_list"),
    path("syllabus/upload/", upload_syllabus, name="upload_syllabus"),

    path("about/", about, name="about"),
    path("contact/", contact, name="contact"),
    path("resources/", resource_views.resource_list, name="resources"),
    path("resources/post/", resource_views.resource_create, name="resource_create"),
    path("resources/bookmarks/", resource_views.resource_bookmarks, name="resource_bookmarks"),
    path("resources/<int:folder_pk>/bookmarks/<int:pk>/", resource_views.resource_bookmark, name="resource_bookmark"),
    path("resources/<int:pk>/", resource_views.resource_folder, name="resource_folder"),
    path("resources/<int:folder_pk>/files/<int:pk>/", resource_views.resource_download, name="resource_download"),
    path("settings/", settings, name="settings"),
    path("settings/calendar/download/", calendar_views.download_calendar, name="calendar_download"),
    path("settings/calendar/google/connect/", calendar_views.google_connect, name="google_calendar_connect"),
    path("settings/calendar/google/callback/", calendar_views.google_callback, name="google_calendar_callback"),
    path("settings/calendar/google/sync/", calendar_views.google_sync_now, name="google_calendar_sync"),
    path("settings/calendar/google/disconnect/", calendar_views.google_disconnect, name="google_calendar_disconnect"),
    path("feature-toggles/", feature_toggle, name="feature_toggle"),
    path("staff/admin-tools/", admin_tools, name="admin_tools"),
    path("staff/impersonate/<int:user_id>/", impersonate_user, name="impersonate_user"),
    path("staff/stop-impersonation/", stop_impersonation, name="stop_impersonation"),
]
