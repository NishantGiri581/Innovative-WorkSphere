from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from cryptography.fernet import InvalidToken


class EncryptedPrivateFileSystemStorage(FileSystemStorage):
    """Encrypt private employee document bytes before they reach disk."""

    def _fernet(self):
        from cryptography.fernet import Fernet, MultiFernet

        keys = getattr(settings, "DOCUMENT_ENCRYPTION_KEYS", [])
        if not keys:
            if settings.DEBUG:
                return None
            raise ImproperlyConfigured("Private document encryption keys are not configured.")
        try:
            return MultiFernet([Fernet(key.encode("ascii")) for key in keys])
        except (ValueError, TypeError, UnicodeError) as exc:
            raise ImproperlyConfigured("DOCUMENT_ENCRYPTION_KEYS must contain valid URL-safe Fernet keys.") from exc

    def _save(self, name, content):
        fernet = self._fernet()
        if fernet is None:
            return super()._save(name, content)
        plaintext = content.read()
        if hasattr(content, "seek"):
            content.seek(0)
        return super()._save(name, ContentFile(fernet.encrypt(plaintext)))

    def _open(self, name, mode="rb"):
        if mode != "rb":
            raise ValueError("Private employee documents are read-only after upload.")
        encrypted = super()._open(name, "rb").read()
        fernet = self._fernet()
        if fernet is None:
            return ContentFile(encrypted)
        try:
            plaintext = fernet.decrypt(encrypted)
        except InvalidToken as exc:
            raise SuspiciousFileOperation("Private employee document could not be authenticated or decrypted.") from exc
        return ContentFile(plaintext)
