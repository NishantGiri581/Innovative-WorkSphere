import time

from django.core.management.base import BaseCommand, CommandError

from automation.services import dispatch_pending_automation_emails, run_due_deadline_rules


class Command(BaseCommand):
    help = "Run due task deadline automation once, or poll continuously when an interval is supplied."

    def add_arguments(self, parser):
        parser.add_argument(
            "--poll-interval", type=int, default=0,
            help="Seconds between runs; omit to run once.",
        )

    def handle(self, *args, **options):
        poll_interval = options["poll_interval"]
        if poll_interval < 0:
            raise CommandError("--poll-interval cannot be negative.")
        while True:
            try:
                created = run_due_deadline_rules()
                emails = dispatch_pending_automation_emails(limit=100)
                self.stdout.write(f"Created {created} task deadline automation execution(s); sent {emails} automation email(s).")
            except Exception as exc:
                self.stderr.write(f"Task deadline automation run failed ({exc.__class__.__name__}).")
                if not poll_interval:
                    raise
            if not poll_interval:
                return
            time.sleep(poll_interval)
