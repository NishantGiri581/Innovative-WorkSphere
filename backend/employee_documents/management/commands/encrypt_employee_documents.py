import uuid

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from employee_documents.models import EmployeeDocument


class Command(BaseCommand):
    help = "Encrypt legacy employee PDFs; use --reencrypt to rotate already encrypted files to the primary key."

    def add_arguments(self, parser):
        parser.add_argument("--reencrypt", action="store_true")

    def handle(self, *args, **options):
        keys = getattr(settings, "DOCUMENT_ENCRYPTION_KEYS", [])
        if not keys:
            raise CommandError("Set DOCUMENT_ENCRYPTION_KEYS before encrypting employee documents.")
        try:
            fernet = MultiFernet([Fernet(key.encode("ascii")) for key in keys])
        except (ValueError, TypeError, UnicodeError) as exc:
            raise CommandError("DOCUMENT_ENCRYPTION_KEYS contains an invalid Fernet key.") from exc

        raw_storage = FileSystemStorage(location=settings.MEDIA_ROOT)
        encrypted_count = 0
        already_encrypted_count = 0
        for document in EmployeeDocument.objects.iterator(chunk_size=100):
            old_name = document.file.name
            with raw_storage.open(old_name, "rb") as stored_file:
                raw_contents = stored_file.read()
            try:
                plaintext = fernet.decrypt(raw_contents)
            except InvalidToken:
                if raw_contents.startswith(b"gAAAA"):
                    raise CommandError(f"Stored document {document.id} is encrypted with an unavailable key or is corrupted.")
                plaintext = raw_contents
            else:
                already_encrypted_count += 1
                if not options["reencrypt"]:
                    continue

            if not plaintext.startswith(b"%PDF-"):
                raise CommandError(f"Stored document {document.id} is not a readable PDF and was left unchanged.")

            new_name = default_storage.save(
                f"employee-documents/{document.organization_id}/{uuid.uuid4().hex}.pdf",
                ContentFile(plaintext),
            )
            try:
                with transaction.atomic():
                    document.file.name = new_name
                    document.save(update_fields=("file",))
                    transaction.on_commit(lambda name=old_name: raw_storage.delete(name))
            except Exception:
                default_storage.delete(new_name)
                raise
            encrypted_count += 1

        self.stdout.write(
            f"Encrypted {encrypted_count} employee document(s); skipped {already_encrypted_count} already encrypted document(s)."
        )
