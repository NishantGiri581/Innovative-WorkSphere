import hashlib
import secrets
from datetime import date, datetime, timedelta, timezone as datetime_timezone

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for
from team_calendar.models import CalendarFeedToken, GoogleCalendarConnection, TeamCalendarEvent
from team_calendar.serializers import TeamCalendarEventSerializer


MANAGEMENT_ROLES = {
    OrganizationMembership.Role.COMPANY_ADMIN,
    OrganizationMembership.Role.HR_ADMIN,
    OrganizationMembership.Role.MANAGER,
    OrganizationMembership.Role.TEAM_LEAD,
}
TEAM_ROLES = {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}


class TeamCalendarMixin:
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(
            Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE
        )
        try:
            self.membership = OrganizationMembership.objects.get(
                organization=self.organization, user=request.user, is_active=True
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None
        if request.method not in {"GET", "HEAD", "OPTIONS"} and self.membership.role not in MANAGEMENT_ROLES:
            raise PermissionDenied("Only management roles can change team calendar events.")

    def get_serializer_context(self):
        return {"request": self.request, "view": self, "organization": self.organization, "membership": self.membership}

    def scoped_events(self):
        events = TeamCalendarEvent.objects.filter(team__organization=self.organization).select_related("team", "created_by")
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            return events.filter(team__memberships__employee__user=self.request.user).distinct()
        if self.membership.role in (OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD):
            return events.filter(team__in=managed_teams_for(self.request.user))
        return events


class TeamCalendarEventListCreateView(TeamCalendarMixin, generics.ListCreateAPIView):
    serializer_class = TeamCalendarEventSerializer

    def get_queryset(self):
        current = timezone.now()
        return self.scoped_events().filter(
            Q(starts_at__gte=current) | Q(repeats_weekly=True, recurrence_until__gte=timezone.localdate())
        )

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        serialized = self.get_serializer(page if page is not None else queryset, many=True).data
        current = timezone.now()
        expanded = []
        for event in serialized:
            starts_at = datetime.fromisoformat(event["starts_at"])
            ends_at = datetime.fromisoformat(event["ends_at"])
            if not event["repeats_weekly"]:
                expanded.append(event)
                continue
            final_date = date.fromisoformat(event["recurrence_until"])
            duration = ends_at - starts_at
            occurrence = starts_at
            while occurrence.date() <= final_date:
                if occurrence >= current:
                    expanded.append({
                        **event,
                        "starts_at": occurrence.isoformat(),
                        "ends_at": (occurrence + duration).isoformat(),
                        "occurrence_key": f"{event['id']}:{occurrence.isoformat()}",
                    })
                occurrence += timedelta(days=7)
        if page is not None:
            return self.get_paginated_response(expanded)
        return Response(expanded)


class TeamCalendarEventDetailView(TeamCalendarMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = TeamCalendarEventSerializer
    lookup_url_kwarg = "event_id"

    def get_queryset(self):
        return self.scoped_events()

    def destroy(self, request, *args, **kwargs):
        event = self.get_object()
        record_audit_event(
            organization=event.team.organization, actor=request.user,
            action="calendar.event_deleted", target_type="TeamCalendarEvent", target_id=event.id,
            metadata={"team_id": str(event.team_id)},
        )
        return super().destroy(request, *args, **kwargs)


class CalendarFeedTokenView(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE)
        if not OrganizationMembership.objects.filter(organization=self.organization, user=request.user, is_active=True).exists():
            raise NotFound("Organization not found.")

    def post(self, request, organization_id):
        raw_token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(raw_token.encode()).hexdigest()
        with transaction.atomic():
            CalendarFeedToken.objects.filter(organization=self.organization, user=request.user, revoked_at__isnull=True).update(revoked_at=timezone.now())
            feed = CalendarFeedToken.objects.create(organization=self.organization, user=request.user, token_digest=digest)
            record_audit_event(organization=self.organization, actor=request.user, action="calendar.feed_created", target_type="CalendarFeedToken", target_id=feed.id)
        response = Response({"url": request.build_absolute_uri(f"/api/v1/organizations/{self.organization.id}/calendar/feeds/{raw_token}.ics")}, status=201)
        response["Cache-Control"] = "private, no-store"
        return response

    def delete(self, request, organization_id):
        now = timezone.now()
        feeds = CalendarFeedToken.objects.filter(organization=self.organization, user=request.user, revoked_at__isnull=True)
        for feed in feeds:
            record_audit_event(organization=self.organization, actor=request.user, action="calendar.feed_revoked", target_type="CalendarFeedToken", target_id=feed.id)
        feeds.update(revoked_at=now)
        return Response(status=204)


def ical_escape(value):
    return str(value or "").replace("\\", "\\\\").replace("\r\n", "\\n").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def ical_time(value):
    return value.astimezone(datetime_timezone.utc).strftime("%Y%m%dT%H%M%SZ")


class CalendarSubscriptionFeedView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, organization_id, token):
        digest = hashlib.sha256(token.encode()).hexdigest()
        feed = get_object_or_404(CalendarFeedToken.objects.select_related("organization", "user"), organization_id=organization_id, token_digest=digest, revoked_at__isnull=True, organization__status=Organization.Status.ACTIVE)
        membership = OrganizationMembership.objects.filter(organization=feed.organization, user=feed.user, is_active=True).first()
        if not membership:
            raise NotFound("Calendar feed not found.")
        current = timezone.now()
        events = TeamCalendarEvent.objects.filter(team__organization=feed.organization).select_related("team")
        if membership.role == OrganizationMembership.Role.EMPLOYEE:
            events = events.filter(team__memberships__employee__user=feed.user).distinct()
        elif membership.role in TEAM_ROLES:
            events = events.filter(team__in=managed_teams_for(feed.user))
        events = events.filter(Q(starts_at__gte=current) | Q(repeats_weekly=True, recurrence_until__gte=timezone.localdate())).order_by("starts_at")
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//WorkSphere//Team Calendar//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
        for event in events:
            lines.extend(("BEGIN:VEVENT", f"UID:{event.id}@worksphere", f"DTSTAMP:{ical_time(event.created_at)}", f"DTSTART:{ical_time(event.starts_at)}", f"DTEND:{ical_time(event.ends_at)}", f"SUMMARY:{ical_escape(event.title)}", f"DESCRIPTION:{ical_escape(event.description)}", f"X-WORKSPHERE-TEAM:{ical_escape(event.team.name)}"))
            if event.repeats_weekly and event.recurrence_until:
                until = datetime.combine(event.recurrence_until, datetime.max.time(), tzinfo=datetime_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                lines.append(f"RRULE:FREQ=WEEKLY;UNTIL={until}")
            lines.append("END:VEVENT")
        lines.append("END:VCALENDAR")
        response = HttpResponse("\r\n".join(lines) + "\r\n", content_type="text/calendar; charset=utf-8")
        response["Content-Disposition"] = 'inline; filename="worksphere-calendar.ics"'
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class GoogleCalendarConnectionView(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(
            Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE,
        )
        self.membership = OrganizationMembership.objects.filter(
            organization=self.organization, user=request.user, is_active=True,
        ).first()
        if not self.membership:
            raise NotFound("Organization not found.")

    def get(self, request, organization_id):
        connected = GoogleCalendarConnection.objects.filter(
            organization=self.organization, user=request.user,
        ).exists()
        return Response({"connected": connected})

    def post(self, request, organization_id):
        from team_calendar.google_calendar import GoogleCalendarError, authorization_url

        try:
            url = authorization_url(organization=self.organization, user=request.user)
        except GoogleCalendarError as exc:
            raise ValidationError({"google_calendar": str(exc)}) from None
        return Response({"authorization_url": url})

    def delete(self, request, organization_id):
        from team_calendar.google_calendar import GoogleCalendarError, revoke_google_calendar

        connection = GoogleCalendarConnection.objects.filter(
            organization=self.organization, user=request.user,
        ).first()
        if connection:
            try:
                revoke_google_calendar(connection=connection)
            except GoogleCalendarError:
                return Response({"detail": "Google access was disconnected in WorkSphere, but Google did not confirm token revocation."}, status=502)
        return Response(status=204)


class GoogleCalendarSyncView(GoogleCalendarConnectionView):
    def post(self, request, organization_id):
        from team_calendar.google_calendar import GoogleCalendarError, sync_google_calendar

        connection = GoogleCalendarConnection.objects.filter(
            organization=self.organization, user=request.user,
        ).first()
        if connection is None:
            raise ValidationError({"google_calendar": "Connect your Google Calendar first."})
        try:
            results = sync_google_calendar(connection=connection)
        except GoogleCalendarError as exc:
            raise ValidationError({"google_calendar": str(exc)}) from None
        return Response({"status": "ok", "results": results})


class GoogleCalendarOAuthCallbackView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        from team_calendar.google_calendar import GoogleCalendarError, complete_authorization

        code = request.query_params.get("code", "")
        state = request.query_params.get("state", "")
        if request.query_params.get("error"):
            message = "Google Calendar authorization was cancelled. Return to WorkSphere and try again."
            return HttpResponse(self._page(message), status=400, content_type="text/html; charset=utf-8")
        try:
            if not code or not state:
                raise GoogleCalendarError("Google Calendar did not return an authorization code.")
            complete_authorization(code=code, state=state)
        except GoogleCalendarError as exc:
            return HttpResponse(self._page(str(exc)), status=400, content_type="text/html; charset=utf-8")
        return HttpResponse(self._page("Google Calendar connected. Return to WorkSphere and select Sync now."), content_type="text/html; charset=utf-8")

    @staticmethod
    def _page(message):
        return (
            "<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Google Calendar · WorkSphere</title>"
            "<body style='font:16px system-ui;margin:3rem auto;max-width:38rem;padding:0 1rem'>"
            f"<h1>{message}</h1><p>You can close this tab and return to WorkSphere.</p></body></html>"
        )
