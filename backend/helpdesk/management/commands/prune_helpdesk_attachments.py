from django.core.management.base import BaseCommand, CommandError

from helpdesk.retention import prune_expired_helpdesk_attachments


class Command(BaseCommand):
    help = "Remove expired private helpdesk attachments under configured organization policies."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--limit", type=int, default=500)

    def handle(self, *args, **options):
        if options["limit"] < 1 or options["limit"] > 5000:
            raise CommandError("--limit must be between 1 and 5000.")
        removed = prune_expired_helpdesk_attachments(dry_run=options["dry_run"], limit=options["limit"])
        action = "Would remove" if options["dry_run"] else "Removed"
        self.stdout.write(f"{action} {removed} expired helpdesk attachment(s).")
