import base64
import hashlib
import json
from collections import defaultdict
from datetime import timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .calendar_export import calendar_events
from .models import FeatureToggle, GoogleCalendarConnection


CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CALENDAR_API = "https://www.googleapis.com/calendar/v3"
SYNC_TIMEOUT = timedelta(minutes=30)


class CalendarSyncError(Exception):
    def __init__(self, message, *, status=None, code=None):
        super().__init__(message)
        self.status = status
        self.code = code


def google_sync_enabled():
    return FeatureToggle.objects.filter(slug=FeatureToggle.GOOGLE_CALENDAR_SYNC, is_active=True).exists()


def google_configured():
    return bool(
        settings.GOOGLE_CALENDAR_CLIENT_ID
        and settings.GOOGLE_CALENDAR_CLIENT_SECRET
        and settings.GOOGLE_CALENDAR_REDIRECT_URI
        and settings.GOOGLE_CALENDAR_TOKEN_KEY
    )


def token_cipher():
    try:
        return Fernet(settings.GOOGLE_CALENDAR_TOKEN_KEY.encode("ascii"))
    except ValueError as exc:
        raise CalendarSyncError("Google Calendar token encryption is misconfigured.") from exc


def request_json(url, *, method="GET", token=None, data=None, form=None):
    headers = {"Accept": "application/json"}
    body = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(form).encode()
    elif data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    try:
        with urlopen(Request(url, data=body, headers=headers, method=method), timeout=10) as response:
            raw = response.read()
        return json.loads(raw) if raw else {}
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read())
            code = payload.get("error") if isinstance(payload, dict) else None
        except (ValueError, OSError):
            code = None
        finally:
            exc.close()
        raise CalendarSyncError("Google Calendar rejected the request.", status=exc.code, code=code) from exc
    except (URLError, OSError, ValueError) as exc:
        raise CalendarSyncError("Google Calendar is temporarily unavailable. Please try again.") from exc


def authorization_url(state, verifier):
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    params = {
        "client_id": settings.GOOGLE_CALENDAR_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_CALENDAR_REDIRECT_URI,
        "response_type": "code",
        "scope": f"openid {CALENDAR_SCOPE}",
        "access_type": "offline",
        "prompt": "select_account consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


def token_request(**form):
    return request_json(TOKEN_URL, method="POST", form={
        "client_id": settings.GOOGLE_CALENDAR_CLIENT_ID,
        "client_secret": settings.GOOGLE_CALENDAR_CLIENT_SECRET,
        **form,
    })


def exchange_code(code, verifier):
    cipher = token_cipher()
    tokens = token_request(
        grant_type="authorization_code", code=code, code_verifier=verifier,
        redirect_uri=settings.GOOGLE_CALENDAR_REDIRECT_URI,
    )
    scopes = tokens.get("scope")
    if scopes is not None and CALENDAR_SCOPE not in scopes.split():
        raise CalendarSyncError("Allow Calendar access to connect Google Calendar.")
    if not tokens.get("access_token") or not tokens.get("refresh_token"):
        raise CalendarSyncError("Google did not grant ongoing access. Please reconnect.")
    account = request_json(
        "https://openidconnect.googleapis.com/v1/userinfo", token=tokens["access_token"],
    )
    if not account.get("sub"):
        raise CalendarSyncError("Google did not return an account identifier.")
    return account["sub"], cipher.encrypt(tokens["refresh_token"].encode()).decode()


def refresh_token(connection):
    try:
        return token_cipher().decrypt(connection.encrypted_refresh_token.encode()).decode()
    except InvalidToken as exc:
        raise CalendarSyncError("Reconnect Google Calendar to restore access.", code="invalid_grant") from exc


def access_token(connection):
    tokens = token_request(grant_type="refresh_token", refresh_token=refresh_token(connection))
    if tokens.get("refresh_token"):
        connection.encrypted_refresh_token = token_cipher().encrypt(tokens["refresh_token"].encode()).decode()
        connection.save(update_fields=["encrypted_refresh_token"])
    if not tokens.get("access_token"):
        raise CalendarSyncError("Google did not return an access token.")
    return tokens["access_token"]


def available_connections():
    return GoogleCalendarConnection.objects.filter(
        Q(sync_started_at__isnull=True) | Q(sync_started_at__lt=timezone.now() - SYNC_TIMEOUT),
    )


def event_collection(connection):
    return f"{CALENDAR_API}/calendars/{quote(connection.calendar_id, safe='')}/events"


def managed_events(connection, token):
    existing = defaultdict(list)
    filters = {
        "privateExtendedProperty": f"spartanExport={connection.export_key}",
        "showDeleted": "false",
        "maxResults": 2500,
    }
    while True:
        page = request_json(f"{event_collection(connection)}?{urlencode(filters)}", token=token)
        for event in page.get("items", []):
            fields = event.get("extendedProperties", {}).get("private", {})
            if fields.get("spartanExport") == str(connection.export_key) and fields.get("assignmentKey"):
                existing[fields["assignmentKey"]].append(event)
        if not page.get("nextPageToken"):
            return existing
        filters["pageToken"] = page["nextPageToken"]


def create_calendar(connection, token):
    calendar = request_json(f"{CALENDAR_API}/calendars", method="POST", token=token, data={
        "summary": "Spartan Planner",
        "description": "Assignment due dates exported by Spartan Planner.",
    })
    if not calendar.get("id"):
        raise CalendarSyncError("Google did not return a calendar identifier.")
    connection.calendar_id = calendar["id"]
    connection.save(update_fields=["calendar_id"])


def delete_event(collection, event, token):
    url = f"{collection}/{quote(event['id'], safe='')}"
    try:
        request_json(url, method="DELETE", token=token)
    except CalendarSyncError as exc:
        if exc.status not in {404, 410}:
            raise


def reconcile(connection, token):
    if not connection.calendar_id:
        create_calendar(connection, token)
    try:
        existing = managed_events(connection, token)
    except CalendarSyncError as exc:
        if exc.status not in {404, 410}:
            raise
        create_calendar(connection, token)
        existing = defaultdict(list)

    collection = event_collection(connection)
    for event in calendar_events(connection.user, connection.source):
        if not event.end_date:
            continue
        payload = {
            "summary": event.title,
            "description": event.description,
            "start": {"date": event.due_date.isoformat()},
            "end": {"date": event.end_date.isoformat()},
            "visibility": "private",
        }
        matches = existing.pop(event.key, [])
        if matches:
            current, *duplicates = matches
            if any(current.get(key) != value for key, value in payload.items()):
                url = f"{collection}/{quote(current['id'], safe='')}"
                request_json(url, method="PATCH", token=token, data=payload)
            for duplicate in duplicates:
                delete_event(collection, duplicate, token)
        else:
            payload["extendedProperties"] = {"private": {
                "spartanExport": str(connection.export_key), "assignmentKey": event.key,
            }}
            request_json(collection, method="POST", token=token, data=payload)

    for matches in existing.values():
        for event in matches:
            delete_event(collection, event, token)


def sync_google(user_id, *, source=None):
    if not google_sync_enabled():
        raise CalendarSyncError("Google Calendar sync is turned off.")
    if not google_configured():
        raise CalendarSyncError("Google Calendar has not been configured.")
    started_at = timezone.now()
    updates = {"sync_started_at": started_at}
    if source is not None:
        updates["source"] = source
    if not available_connections().filter(user_id=user_id, needs_reconnect=False).update(**updates):
        raise CalendarSyncError("Google Calendar is disconnected or a sync is already running.")

    try:
        connection = GoogleCalendarConnection.objects.select_related("user").get(user_id=user_id)
        reconcile(connection, access_token(connection))
        connection.last_synced_at = timezone.now()
        connection.save(update_fields=["last_synced_at"])
    except CalendarSyncError as exc:
        if exc.status == 401 or exc.code == "invalid_grant":
            GoogleCalendarConnection.objects.filter(user_id=user_id, sync_started_at=started_at).update(needs_reconnect=True)
            raise CalendarSyncError("Google access expired. Reconnect your account in Settings.") from exc
        raise
    finally:
        GoogleCalendarConnection.objects.filter(user_id=user_id, sync_started_at=started_at).update(sync_started_at=None)
