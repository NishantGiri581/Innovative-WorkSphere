import uuid

from django.db import models
from django.db.models import F, Q

from people.models import Team


class TeamCalendarEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="calendar_events")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    repeats_weekly = models.BooleanField(default=False)
    recurrence_until = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="created_calendar_events")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="calendar_event_end_after_start"),
            models.CheckConstraint(
                condition=Q(repeats_weekly=False) | Q(recurrence_until__isnull=False),
                name="calendar_weekly_repeat_until_valid",
            ),
        ]
        indexes = [models.Index(fields=["team", "starts_at"], name="calendar_team_start_idx")]

    def __str__(self):
        return f"{self.title} — {self.team.name}"


class CalendarFeedToken(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="calendar_feed_tokens")
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="calendar_feed_tokens")
    token_digest = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("organization", "user"), condition=models.Q(revoked_at__isnull=True), name="one_active_calendar_feed_per_user")]


class GoogleCalendarConnection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="google_calendar_connections")
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="google_calendar_connections")
    refresh_token_encrypted = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("organization", "user"), name="one_google_calendar_per_org_user")]


class GoogleCalendarEventMapping(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    connection = models.ForeignKey(GoogleCalendarConnection, on_delete=models.CASCADE, related_name="event_mappings")
    local_event_id = models.UUIDField()
    google_event_id = models.CharField(max_length=160)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("connection", "local_event_id"), name="google_calendar_local_event_uniq")]
