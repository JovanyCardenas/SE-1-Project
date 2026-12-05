from secrets import compare_digest, token_urlsafe

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .calendar_export import ExportSource, calendar_events, icalendar
from .google_calendar import (
    CalendarSyncError, authorization_url, available_connections, exchange_code,
    google_configured, google_sync_enabled, sync_google,
)
from .models import DemoAccount, GoogleCalendarConnection


def google_link_allowed(request):
    return (
        not request.session.get("_impersonator_id")
        and not DemoAccount.objects.filter(user=request.user).exists()
    )


@login_required
@never_cache
@require_GET
def download_calendar(request):
    source = request.GET.get("source", ExportSource.ALL)
    if source not in ExportSource.values:
        return HttpResponseBadRequest("Invalid calendar export selection.")
    response = HttpResponse(
        icalendar(calendar_events(request.user, source)),
        content_type="text/calendar; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="spartan-planner.ics"'
    return response


@login_required
@never_cache
@require_POST
def google_connect(request):
    if not google_link_allowed(request) or not google_sync_enabled():
        raise PermissionDenied
    if not google_configured():
        messages.error(request, "Google Calendar has not been configured.")
        return redirect("settings")
    source = request.POST.get("source", ExportSource.ALL)
    if source not in ExportSource.values:
        return HttpResponseBadRequest("Invalid calendar export selection.")
    state, verifier = token_urlsafe(32), token_urlsafe(48)
    request.session["google_calendar_oauth"] = {
        "state": state, "verifier": verifier, "user_id": str(request.user.pk),
        "created": int(timezone.now().timestamp()), "source": source,
    }
    return redirect(authorization_url(state, verifier))


@login_required
@never_cache
@require_GET
def google_callback(request):
    if not google_link_allowed(request) or not google_sync_enabled():
        raise PermissionDenied
    pending = request.session.get("google_calendar_oauth")
    state = request.GET.get("state", "")
    if (
        not pending or pending["user_id"] != str(request.user.pk)
        or not state.isascii() or not compare_digest(pending["state"], state)
        or not 0 <= timezone.now().timestamp() - pending["created"] <= 600
    ):
        return HttpResponseBadRequest("This Google Calendar connection request expired or is invalid.")
    request.session.pop("google_calendar_oauth")
    if not google_configured() or not request.GET.get("code") or request.GET.get("error"):
        messages.error(request, "Google Calendar connection was not completed.")
        return redirect("settings")

    try:
        subject, encrypted_token = exchange_code(request.GET["code"], pending["verifier"])
        with transaction.atomic():
            connection, created = GoogleCalendarConnection.objects.get_or_create(
                user=request.user, defaults={
                    "google_subject": subject, "encrypted_refresh_token": encrypted_token,
                    "source": pending["source"],
                },
            )
            if not created:
                if connection.google_subject != subject:
                    raise CalendarSyncError("Reconnect using the same Google account, or disconnect it first.")
                if not available_connections().filter(pk=connection.pk).update(
                    encrypted_refresh_token=encrypted_token, needs_reconnect=False, source=pending["source"],
                ):
                    raise CalendarSyncError("A sync is running. Try reconnecting again shortly.")
    except CalendarSyncError as exc:
        messages.error(request, str(exc))
    except IntegrityError:
        messages.error(request, "This Google account is already linked to another planner account.")
    else:
        run_google_sync(request)
    return redirect("settings")


def run_google_sync(request, *, source=None):
    try:
        sync_google(request.user.pk, source=source)
    except CalendarSyncError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Assignments synced to Google Calendar.")


@login_required
@require_POST
def google_sync_now(request):
    if not google_link_allowed(request) or not google_sync_enabled():
        raise PermissionDenied
    source = request.POST.get("source", ExportSource.ALL)
    if source not in ExportSource.values:
        return HttpResponseBadRequest("Invalid calendar export selection.")
    run_google_sync(request, source=source)
    return redirect("settings")


@login_required
@require_POST
def google_disconnect(request):
    if not google_link_allowed(request):
        raise PermissionDenied
    claimed_at = timezone.now()
    if available_connections().filter(user=request.user).update(sync_started_at=claimed_at):
        GoogleCalendarConnection.objects.filter(user=request.user, sync_started_at=claimed_at).delete()
        request.session.pop("google_calendar_oauth", None)
        messages.success(request, "Google Calendar disconnected. The exported calendar remains in Google.")
    else:
        messages.error(request, "Google Calendar is disconnected or a sync is already running.")
    return redirect("settings")
