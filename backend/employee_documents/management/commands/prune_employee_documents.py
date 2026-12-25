import time
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from audit.services import record_audit_event
from employee_documents.models import EmployeeDocument, EmployeeDocumentRetentionPolicy


def prune_expired_employee_documents(*, execute=False, now=None):
    current = now or timezone.now()
    total = 0
    for policy in EmployeeDocumentRetentionPolicy.objects.select_related("organization").iterator(chunk_size=100):
        cutoff = current - timedelta(days=policy.retention_days)
        documents = EmployeeDocument.objects.filter(
            organization=policy.organization,
            created_at__lt=cutoff,
        ).select_related("employee")
        if not execute:
            total += documents.count()
            continue
        for document in documents.iterator(chunk_size=100):
            file_name = document.file.name
            with transaction.atomic():
                record_audit_event(
                    organization=document.organization,
                    actor=policy.updated_by,
                    action="employee_document.retention_pruned",
                    target_type="EmployeeDocument",
                    target_id=document.id,
                    metadata={"employee_id": str(document.employee_id), "retention_days": policy.retention_days},
                )
                document.delete()
                transaction.on_commit(lambda name=file_name, storage=document.file.storage: storage.delete(name))
            total += 1
    return total


class Command(BaseCommand):
    help = "Preview or execute per-organization employee document retention policies."

    def add_arguments(self, parser):
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--poll-interval", type=int, default=0)

    def handle(self, *args, **options):
        poll_interval = options["poll_interval"]
        if poll_interval < 0:
            raise CommandError("--poll-interval cannot be negative.")
        if poll_interval and not options["execute"]:
            raise CommandError("--poll-interval requires --execute.")
        while True:
            count = prune_expired_employee_documents(execute=options["execute"])
            verb = "Deleted" if options["execute"] else "Would delete"
            self.stdout.write(f"{verb} {count} employee document(s).")
            if not poll_interval:
                return
            time.sleep(poll_interval)
