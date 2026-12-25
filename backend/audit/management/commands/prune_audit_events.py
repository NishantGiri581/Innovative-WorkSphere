import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.utils import timezone

from audit.models import AuditEvent, AuditRetentionPolicy
from audit.services import record_audit_event


class Command(BaseCommand):
    help = "Show or delete audit events older than configured organization retention periods."

    def add_arguments(self, parser):
        parser.add_argument("--execute", action="store_true", help="Delete eligible events; default is a dry run.")
        parser.add_argument("--organization", help="Limit work to one organization UUID.")
        parser.add_argument("--poll-interval", type=int, default=0, help="Repeat after this many seconds; zero runs once.")

    def handle(self, *args, **options):
        if options["poll_interval"] < 0:
            raise ValueError("--poll-interval cannot be negative.")
        while True:
            self.prune(options)
            if not options["poll_interval"]:
                break
            time.sleep(options["poll_interval"])

    def prune(self, options):
        policies = AuditRetentionPolicy.objects.select_related("organization").order_by("organization_id")
        if options["organization"]:
            policies = policies.filter(organization_id=options["organization"])
        mode = "Deleting" if options["execute"] else "Would delete"
        total = 0
        for initial_policy in policies.iterator(chunk_size=100):
            with transaction.atomic():
                policy = AuditRetentionPolicy.objects.select_for_update().select_related("organization").get(
                    pk=initial_policy.pk
                )
                cutoff = timezone.now() - timedelta(days=policy.retention_days)
                eligible = AuditEvent.objects.filter(
                    organization=policy.organization, created_at__lt=cutoff
                )
                eligible_count = eligible.count()
                if options["execute"] and eligible_count:
                    if connection.vendor == "postgresql":
                        with connection.cursor() as cursor:
                            cursor.execute("SELECT set_config('worksphere.audit_retention_prune', 'on', true)")
                    record_audit_event(
                        organization=policy.organization,
                        actor=None,
                        action="audit.retention_pruned",
                        target_type="Organization",
                        target_id=policy.organization_id,
                        metadata={"retention_days": policy.retention_days, "deleted_count": eligible_count},
                    )
                    deleted = 0
                    while True:
                        batch_ids = list(eligible.order_by("created_at").values_list("pk", flat=True)[:1000])
                        if not batch_ids:
                            break
                        deleted += AuditEvent.objects.filter(pk__in=batch_ids)._raw_delete(using=eligible.db)
                    eligible_count = deleted
                self.stdout.write(
                    f"{mode} {eligible_count} event(s) for organization {policy.organization_id} "
                    f"older than {cutoff.isoformat()}."
                )
                total += eligible_count
        self.stdout.write(self.style.SUCCESS(f"{mode} {total} audit event(s) total."))
