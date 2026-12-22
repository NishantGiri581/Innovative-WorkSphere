from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    def _make_hash_value(self, user, timestamp):
        return f"{user.pk}{user.password}{timestamp}{user.is_active}{user.is_email_verified}{user.email}"


email_verification_token_generator = EmailVerificationTokenGenerator()


def send_verification_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token_generator.make_token(user)
    verification_url = (
        f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email#uid={uid}&token={token}"
    )
    send_mail(
        subject="Verify your Innovative WorkSphere account",
        message=f"Verify your email address to activate your account:\n\n{verification_url}\n",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def send_password_reset_email(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = email_verification_token_generator.make_token(user)
    reset_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/reset-password#uid={uid}&token={token}"
    send_mail(
        subject="Reset your Innovative WorkSphere password",
        message=f"Use this link to set a new password:\n\n{reset_url}\n",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
