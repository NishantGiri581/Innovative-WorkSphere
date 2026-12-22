import time

from django.core.management.base import BaseCommand, CommandError

from notifications.outbox import dispatch_pending_notifications


class Command(BaseCommand):
    help = "Dispatch queued notification events to authenticated WebSocket groups."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process one batch and exit.")
        parser.add_argument("--poll-interval", type=float, default=2.0)
        parser.add_argument("--batch-size", type=int, default=100)

    def handle(self, *args, **options):
        poll_interval = options["poll_interval"]
        batch_size = options["batch_size"]
        if poll_interval <= 0 or batch_size <= 0:
            raise CommandError("poll interval and batch size must be positive")
        while True:
            sent_count = dispatch_pending_notifications(limit=batch_size)
            if sent_count:
                self.stdout.write(f"Dispatched {sent_count} notification(s).")
            if options["once"]:
                return
            time.sleep(poll_interval)
