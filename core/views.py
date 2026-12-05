from calendar import monthrange
from collections import defaultdict
from datetime import date
from itertools import islice

from django.shortcuts import render, redirect, get_object_or_404
from django.conf import settings as django_settings
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from .models import *
from .calendar_export import ExportSource
from .calendar_items import dated_planner_items
from .calendar_views import google_link_allowed
from .google_calendar import google_configured, google_sync_enabled
from .forms import SiteBannerForm
from .signals import DEFAULT_TOGGLES
from django.contrib import messages
from django.contrib.auth import login, get_user_model
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from accounts.forms import PlannerSettingsForm, ReminderSettingsForm
from accounts.models import Profile
from academics.models import Course, CourseResourceBookmark
from planner.workload import weekly_remaining_work

from .demo import (
    DemoAccountError, create_demo_account, delete_demo_account, demo_password,
    find_demo_account, reset_demo_password,
)

User = get_user_model()


# ADMINISTRATOR TOOLS
@never_cache
@staff_member_required
def admin_tools(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    system_setting = SystemSetting.load()
    banners = SiteBanner.objects.order_by("-created_at", "-pk")
    banner_form = SiteBannerForm()
    recent_users = User.objects.exclude(id=request.user.id).order_by("-date_joined")[:15]

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "seed_default_toggles":
            created_count = 0
            for toggle_data in DEFAULT_TOGGLES:
                _, created = FeatureToggle.objects.get_or_create(
                    slug=toggle_data["slug"],
                    defaults={
                        "name": toggle_data["name"],
                        "is_active": toggle_data["is_active"],
                    },
                )
                if created:
                    created_count += 1
            messages.success(
                request,
                f"Default feature toggles synchronized. ({created_count} newly created)",
            )

        elif action == "create_demo":
            try:
                created = create_demo_account()
            except DemoAccountError as error:
                messages.error(request, str(error))
            else:
                messages.success(request, "Demo account created." if created else "Demo account already exists.")

        elif action == "reset_demo_password":
            if reset_demo_password():
                messages.success(request, "Demo password generated.")
            else:
                messages.error(request, "No active demo account exists.")

        elif action == "delete_demo":
            if delete_demo_account():
                messages.success(request, "Demo account deleted.")
            else:
                messages.error(request, "No managed demo account exists.")

        elif action == "login_demo":
            account = find_demo_account(DemoAccount.objects.select_related("user").filter(user__is_active=True))
            if account is not None:
                return start_impersonation(request, account.user, destination="dashboard")
            messages.error(request, "No active demo account exists.")

        elif action == "update_maintenance":
            system_setting.maintenance_mode = "maintenance_mode" in request.POST
            system_setting.maintenance_message = request.POST.get("maintenance_message", "")
            system_setting.save()
            messages.success(request, "Maintenance settings updated.")

        elif action == "create_banner":
            banner_form = SiteBannerForm(request.POST)
            if banner_form.is_valid():
                with transaction.atomic():
                    SystemSetting.objects.select_for_update().get(pk=system_setting.pk)
                    SiteBanner.objects.filter(is_active=True).update(is_active=False)
                    banner_form.instance.is_active = True
                    banner_form.save()
                messages.success(request, "Banner published.")
                return redirect("admin_tools")

        elif action == "toggle_banner":
            banner_id = request.POST.get("banner_id", "")
            if not banner_id.isascii() or not banner_id.isdecimal() or len(banner_id) > 18:
                messages.error(request, "Select a valid banner.")
            else:
                with transaction.atomic():
                    SystemSetting.objects.select_for_update().get(pk=system_setting.pk)
                    banner = get_object_or_404(SiteBanner, pk=int(banner_id))
                    if not banner.is_active:
                        SiteBanner.objects.filter(is_active=True).update(is_active=False)
                    banner.is_active = not banner.is_active
                    banner.save(update_fields=["is_active"])
                messages.success(request, "Banner activated." if banner.is_active else "Banner deactivated.")

        if action != "create_banner":
            return redirect("admin_tools")

    account = find_demo_account(DemoAccount.objects.select_related("user"))
    return render(
        request,
        "admin/admin_tools.html",
        {
            "system_setting": system_setting,
            "banners": banners,
            "banner_form": banner_form,
            "recent_users": recent_users,
            "demo_account": account,
            "demo_password": demo_password(account),
        },
    )


@staff_member_required
def impersonate_user(request, user_id):
    if not request.user.is_superuser:
        raise PermissionDenied

    target_user = get_object_or_404(User, id=user_id)
    return start_impersonation(request, target_user)


def start_impersonation(request, target_user, destination="home"):
    # Store real superuser ID before login replaces the session.
    current_admin_id = request.session.get("_impersonator_id") or request.user.id
    login(request, target_user)
    request.session["_impersonator_id"] = current_admin_id

    messages.warning(request, f"You are now impersonating {target_user.username}.")
    return redirect(destination)


def stop_impersonation(request):
    impersonator_id = request.session.get("_impersonator_id")
    if not impersonator_id:
        return redirect("home")

    admin_user = get_object_or_404(User, id=impersonator_id)
    login(request, admin_user)
    request.session.pop("_impersonator_id", None)

    messages.success(request, "Returned to your superuser account.")
    return redirect("admin_tools")

@staff_member_required
def feature_toggle(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    if request.method == "POST":
        toggle_id = request.POST.get("toggle_id")
        toggle = FeatureToggle.objects.get(id=toggle_id)
        toggle.is_active = not toggle.is_active
        toggle.save()
        return redirect("feature_toggle")

    toggles = FeatureToggle.objects.all()
    return render(request, "admin/feature_toggle.html", {"toggles": toggles})




# NON ADMIN VIEWS
def coming_soon(request):
    return render(request, "coming_soon.html")

def home(request):
    return render(request, "pages/home.html")

def about(request):
    return render(request, "pages/about.html")

def contact(request):
    return render(request, "pages/contact.html")

@login_required
def settings(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    submitted = request.POST if request.method == "POST" else None
    reminders_submitted = submitted is not None and submitted.get("action") == "email_reminders"
    reminders_allowed = not request.session.get("_impersonator_id") and not DemoAccount.objects.filter(user=request.user).exists()
    form = PlannerSettingsForm(None if reminders_submitted else submitted, instance=profile)
    reminder_form = ReminderSettingsForm(submitted if reminders_submitted else None, instance=profile)
    if reminders_submitted:
        if not reminders_allowed:
            raise PermissionDenied
        if reminder_form.is_valid():
            preferences = reminder_form.save(commit=False)
            preferences.save(update_fields=["email_reminders_enabled", "reminder_source", "reminder_days"])
            messages.success(request, "Email reminder preferences saved.")
            return redirect(f"{reverse('settings')}#email-reminders")
    elif submitted is not None and form.is_valid():
        preferences = form.save(commit=False)
        preferences.save(update_fields=["theme", "calendar_view"])
        messages.success(request, "Planner preferences saved.")
        return redirect("settings")
    allowed = google_link_allowed(request)
    connection = GoogleCalendarConnection.objects.filter(user=request.user).first() if allowed else None
    return render(request, "pages/settings.html", {
        "form": form,
        "reminder_form": reminder_form,
        "reminders_allowed": reminders_allowed,
        "reminder_delivery_enabled": django_settings.EMAIL_REMINDERS_ENABLED,
        "export_sources": ExportSource.choices,
        "google_allowed": allowed,
        "google_sync_available": google_sync_enabled() and google_configured(),
        "google_connection": connection,
    })

@login_required
@never_cache
def dashboard(request):
    today = timezone.localdate()
    return render(request, "pages/dashboard.html", {
        "courses": Course.objects.filter(enrollments__user=request.user),
        "assignments": list(islice(
            dated_planner_items(request.user, upcoming=True, first_date=today), 5,
        )),
        "week": weekly_remaining_work(request.user, today),
        "saved_resources": CourseResourceBookmark.visible_for(request.user)[:3],
    })


@login_required
@never_cache
def calendar_view(request):
    profile = getattr(request.user, "profile", None)
    default_view = profile.calendar_view if profile else Profile.CalendarView.SCHEDULE
    view = request.GET.get("view", default_view)
    if view not in {"week", "month"}:
        return render(request, "pages/calendar.html", {
            "view": "schedule",
            "assignments": list(dated_planner_items(request.user, include_completion=True)),
        })

    today = timezone.localdate()
    try:
        selected = date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        selected = today

    # Ordinals allow padding the last week without overflowing date.max.
    selected_day = selected.toordinal()
    if view == "month":
        first = selected_day - selected.day + 1
        last = first + monthrange(selected.year, selected.month)[1] - 1
    else:
        first = selected_day - selected.weekday()
        last = first + 6

    max_day = date.max.toordinal()
    first_date = date.fromordinal(first)
    last_date = date.fromordinal(min(last, max_day))
    items_by_date = defaultdict(list)
    for item in dated_planner_items(
        request.user, include_completion=True, first_date=first_date, last_date=last_date,
    ):
        items_by_date[item.due_date].append(item)

    weeks = []
    grid_start = first - first_date.weekday()
    for start in range(grid_start, last + 1, 7):
        week = []
        for ordinal in range(start, start + 7):
            if first <= ordinal <= min(last, max_day):
                day = date.fromordinal(ordinal)
                week.append({"date": day, "items": items_by_date[day]})
            else:
                week.append(None)
        weeks.append(week)

    previous = first - (7 if view == "week" else 1)
    following = last + 1
    return render(request, "pages/calendar.html", {
        "view": view,
        "selected": selected,
        "today": today,
        "first_date": first_date,
        "last_date": last_date,
        "previous": date.fromordinal(previous) if previous >= 1 else None,
        "following": date.fromordinal(following) if following <= max_day else None,
        "weeks": weeks,
    })


@login_required
def course_list(request):
    return render(request, "pages/course_list.html", {
        "courses": Course.objects.filter(enrollments__user=request.user),
    })
