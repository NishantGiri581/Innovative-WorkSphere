import base64
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core import signing
from django.utils import timezone

from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for
from team_calendar.models import GoogleCalendarConnection, GoogleCalendarEventMapping, TeamCalendarEvent


GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GOOGLE_CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
STATE_SALT = "team-calendar.google-oauth"
REQUEST_TIMEOUT = 12


class GoogleCalendarError(Exception):
    pass


def _oauth_settings():
    client_id = getattr(settings, "GOOGLE_CALENDAR_CLIENT_ID", "")
    client_secret = getattr(settings, "GOOGLE_CALENDAR_CLIENT_SECRET", "")
    redirect_uri = getattr(settings, "GOOGLE_CALENDAR_REDIRECT_URI", "")
    if not client_id or not client_secret or not redirect_uri:
        raise GoogleCalendarError("Google Calendar OAuth is not configured for this deployment.")
    return client_id, client_secret, redirect_uri


def _fernet():
    keys = getattr(settings, "DOCUMENT_ENCRYPTION_KEYS", [])
    if not keys:
        raise GoogleCalendarError("Managed encryption keys are required for Google Calendar tokens.")
    try:
        return MultiFernet([Fernet(key.encode("ascii")) for key in keys])
    except (ValueError, TypeError) as exc:
        raise GoogleCalendarError("Managed encryption keys are invalid.") from exc


def _request_json(url, *, method="POST", data=None, access_token=None):
    headers = {"Accept": "application/json"}
    body = None
    if data is not None:
        body = urlencode(data).encode("utf-8") if isinstance(data, dict) else json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded" if isinstance(data, dict) else "application/json"
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            payload = response.read()
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", "provider_error")
        except (ValueError, UnicodeDecodeError, AttributeError):
            detail = "provider_error"
        raise GoogleCalendarError(f"Google Calendar request failed (status {exc.code}, {str(detail)[:80]}).") from None
    except (TimeoutError, URLError, OSError):
        raise GoogleCalendarError("Google Calendar could not be reached. Try again shortly.") from None
    if not payload:
        return {}
    try:
        return json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise GoogleCalendarError("Google Calendar returned an invalid response.") from None


def authorization_url(*, organization, user):
    client_id, _client_secret, redirect_uri = _oauth_settings()
    state = signing.dumps({"organization": str(organization.id), "user": str(user.id)}, salt=STATE_SALT)
    return f"{GOOGLE_AUTHORIZE_URL}?{urlencode({
        'client_id': client_id,
        'redirect_uri': redirect_uri,
        'response_type': 'code',
        'scope': GOOGLE_CALENDAR_SCOPE,
        'access_type': 'offline',
        'include_granted_scopes': 'true',
        'prompt': 'consent',
        'state': state,
    })}"


def complete_authorization(*, code, state):
    client_id, client_secret, redirect_uri = _oauth_settings()
    try:
        payload = signing.loads(state, salt=STATE_SALT, max_age=600)
        organization = Organization.objects.get(id=payload["organization"], status=Organization.Status.ACTIVE)
        membership = OrganizationMembership.objects.get(
            organization=organization, user_id=payload["user"], is_active=True,
        )
    except (signing.BadSignature, signing.SignatureExpired, KeyError, Organization.DoesNotExist,
            OrganizationMembership.DoesNotExist, ValueError):
        raise GoogleCalendarError("Google Calendar authorization expired. Start again from WorkSphere.") from None

    tokens = _request_json(GOOGLE_TOKEN_URL, data={
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    })
    refresh_token = tokens.get("refresh_token")
    connection = GoogleCalendarConnection.objects.filter(organization=organization, user=membership.user).first()
    if not refresh_token and connection:
        refresh_token = _fernet().decrypt(bytes(connection.refresh_token_encrypted)).decode("utf-8")
    if not refresh_token:
        raise GoogleCalendarError("Google did not return a refresh token. Reconnect and approve offline access.")
    encrypted_token = _fernet().encrypt(refresh_token.encode("utf-8"))
    connection, _created = GoogleCalendarConnection.objects.update_or_create(
        organization=organization,
        user=membership.user,
        defaults={"refresh_token_encrypted": encrypted_token},
    )
    return connection


def _access_token(connection):
    _client_id, client_secret, _redirect_uri = _oauth_settings()
    refresh_token = _fernet().decrypt(bytes(connection.refresh_token_encrypted)).decode("utf-8")
    result = _request_json(GOOGLE_TOKEN_URL, data={
        "client_id": settings.GOOGLE_CALENDAR_CLIENT_ID,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    })
    token = result.get("access_token")
    if not token:
        raise GoogleCalendarError("Google did not return an access token. Reconnect the calendar.")
    return token


def _visible_events(connection):
    events = TeamCalendarEvent.objects.filter(team__organization=connection.organization).select_related("team")
    role = OrganizationMembership.objects.filter(
        organization=connection.organization, user=connection.user, is_active=True,
    ).values_list("role", flat=True).first()
    if role in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
        return events
    if role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
        return events.filter(team__in=managed_teams_for(connection.user))
    return events.filter(team__memberships__employee__user=connection.user).distinct()


def _event_payload(event):
    payload = {
        "summary": event.title,
        "description": event.description,
        "start": {"dateTime": event.starts_at.isoformat(), "timeZone": event.team.organization.timezone},
        "end": {"dateTime": event.ends_at.isoformat(), "timeZone": event.team.organization.timezone},
    }
    if event.repeats_weekly and event.recurrence_until:
        payload["recurrence"] = [f"RRULE:FREQ=WEEKLY;UNTIL={event.recurrence_until:%Y%m%d}T235959Z"]
    return payload


def _upsert_google_event(*, access_token, event, mapping):
    if mapping:
        try:
            updated = _request_json(
                f"{GOOGLE_EVENTS_URL}/{mapping.google_event_id}",
                method="PATCH", data=_event_payload(event), access_token=access_token,
            )
            return mapping, updated
        except GoogleCalendarError as exc:
            if "status 404" not in str(exc):
                raise
    created = _request_json(GOOGLE_EVENTS_URL, method="POST", data=_event_payload(event), access_token=access_token)
    external_id = created.get("id")
    if not external_id:
        raise GoogleCalendarError("Google Calendar did not return an event ID.")
    if mapping:
        mapping.google_event_id = external_id
        mapping.save(update_fields=("google_event_id", "updated_at"))
    else:
        mapping = GoogleCalendarEventMapping.objects.create(
            connection=event._google_connection,
            local_event_id=event.id,
            google_event_id=external_id,
        )
    return mapping, created


def sync_google_calendar(*, connection):
    access_token = _access_token(connection)
    events = list(_visible_events(connection))
    event_ids = {event.id for event in events}
    mappings = {
        item.local_event_id: item
        for item in connection.event_mappings.filter(local_event_id__in=event_ids)
    }
    created = updated = deleted = 0
    for event in events:
        event._google_connection = connection
        mapping = mappings.get(event.id)
        existed = mapping is not None
        _upsert_google_event(access_token=access_token, event=event, mapping=mapping)
        if existed:
            updated += 1
        else:
            created += 1
    stale = connection.event_mappings.exclude(local_event_id__in=event_ids)
    for mapping in stale.iterator(chunk_size=100):
        try:
            _request_json(
                f"{GOOGLE_EVENTS_URL}/{mapping.google_event_id}",
                method="DELETE", access_token=access_token,
            )
        except GoogleCalendarError as exc:
            if "status 404" not in str(exc):
                raise
        mapping.delete()
        deleted += 1
    return {"created": created, "updated": updated, "deleted": deleted}


def revoke_google_calendar(*, connection):
    try:
        refresh_token = _fernet().decrypt(bytes(connection.refresh_token_encrypted)).decode("utf-8")
        _request_json(GOOGLE_REVOKE_URL, data={"token": refresh_token})
    finally:
        connection.delete()
