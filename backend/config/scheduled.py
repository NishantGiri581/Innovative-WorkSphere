import hmac
import logging

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


logger = logging.getLogger(__name__)


class ScheduledWorkView(APIView):
    """Small, authenticated Vercel Cron entry point for idempotent database jobs."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        secret = getattr(settings, "CRON_SECRET", "")
        supplied = request.headers.get("Authorization", "")
        if not secret or not hmac.compare_digest(supplied, f"Bearer {secret}"):
            return Response({"detail": "Not found."}, status=404)

        try:
            from automation.services import dispatch_pending_automation_emails, run_due_deadline_rules
            from helpdesk.management.commands.dispatch_helpdesk_sla_reminders import dispatch_due_helpdesk_sla_reminders
            from helpdesk.retention import prune_expired_helpdesk_attachments
            from notifications.outbox import dispatch_pending_notifications

            result = {
                "deadline_rules": run_due_deadline_rules(),
                "automation_emails": dispatch_pending_automation_emails(limit=100),
                "helpdesk_reminders": dispatch_due_helpdesk_sla_reminders(),
                "helpdesk_attachments_pruned": prune_expired_helpdesk_attachments(limit=500),
                "notification_deliveries": dispatch_pending_notifications(limit=100),
            }
        except Exception as exc:
            logger.exception("Scheduled WorkSphere jobs failed (%s).", exc.__class__.__name__)
            return Response({"detail": "Scheduled work failed."}, status=503)
        return Response({"status": "ok", "jobs": result})
