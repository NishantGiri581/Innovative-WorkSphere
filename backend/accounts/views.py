from django.contrib.auth import get_user_model
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import AuthenticationFailed, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenRefreshSerializer

from accounts.serializers import (
    EmailVerificationSerializer,
    LogoutSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegistrationSerializer,
)
from accounts.cookies import clear_auth_cookies, set_auth_cookies
from accounts.services import (
    email_verification_token_generator,
    send_password_reset_email,
    send_verification_email,
)
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken


class RegistrationView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "registration"

    def post(self, request):
        serializer = RegistrationSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user, organization = serializer.save()
        send_verification_email(user)
        response = RegistrationSerializer((user, organization), context={"request": request}).data
        return Response(response, status=status.HTTP_201_CREATED)


class EmailVerificationView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = EmailVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user_id = force_str(urlsafe_base64_decode(serializer.validated_data["uid"]))
            user = get_user_model().objects.get(pk=user_id)
        except (TypeError, ValueError, OverflowError, get_user_model().DoesNotExist):
            raise NotFound("Verification link is invalid or expired.") from None

        if user.is_email_verified and user.is_active:
            return Response({"detail": "Email is already verified."}, status=status.HTTP_200_OK)
        if not email_verification_token_generator.check_token(user, serializer.validated_data["token"]):
            raise ValidationError({"token": "Verification link is invalid or expired."})

        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=user.pk)
            if not email_verification_token_generator.check_token(user, serializer.validated_data["token"]):
                raise ValidationError({"token": "Verification link is invalid or expired."})
            user.is_email_verified = True
            user.is_active = True
            user.save(update_fields=("is_email_verified", "is_active"))
        return Response({"detail": "Email verified."}, status=status.HTTP_200_OK)


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = get_user_model().objects.filter(
            email__iexact=serializer.validated_data["email"].strip(),
            is_active=True,
            is_email_verified=True,
        ).first()
        if user:
            send_password_reset_email(user)
        return Response(
            {"detail": "If an active verified account exists, a password reset link has been sent."},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user_id = force_str(urlsafe_base64_decode(serializer.validated_data["uid"]))
            user = get_user_model().objects.get(pk=user_id, is_active=True, is_email_verified=True)
        except (TypeError, ValueError, OverflowError, get_user_model().DoesNotExist):
            raise NotFound("Password reset link is invalid or expired.") from None

        token = serializer.validated_data["token"]
        if not email_verification_token_generator.check_token(user, token):
            raise ValidationError({"token": "Password reset link is invalid or expired."})
        try:
            validate_password(serializer.validated_data["password"], user=user)
        except DjangoValidationError as error:
            raise ValidationError({"password": error.messages}) from None

        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=user.pk)
            if not email_verification_token_generator.check_token(user, token):
                raise ValidationError({"token": "Password reset link is invalid or expired."})
            user.set_password(serializer.validated_data["password"])
            user.save(update_fields=("password",))
            outstanding = OutstandingToken.objects.select_for_update().filter(user=user)
            for refresh_token in outstanding:
                BlacklistedToken.objects.get_or_create(token=refresh_token)
        return Response({"detail": "Password has been reset."}, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_value = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME) or request.data.get("refresh")
        serializer = LogoutSerializer(data={"refresh": refresh_value})
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
        except TokenError:
            raise ValidationError({"refresh": "Refresh token is invalid."}) from None

        token_user_id = token.payload.get(api_settings.USER_ID_CLAIM)
        if str(token_user_id) != str(request.user.pk):
            raise PermissionDenied("This refresh token belongs to another user.")

        token.blacklist()
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_auth_cookies(response)
        return response


class LoginView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        SessionAuthentication().enforce_csrf(request)
        response = super().post(request, *args, **kwargs)
        if response.status_code == status.HTTP_200_OK:
            set_auth_cookies(response, access=response.data["access"], refresh=response.data["refresh"])
            response.data = {"detail": "Signed in."}
        return response


class DesktopLoginView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class CsrfTokenView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class CookieTokenRefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        refresh = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME)
        if not refresh:
            return Response({"detail": "Refresh cookie is missing."}, status=status.HTTP_401_UNAUTHORIZED)
        SessionAuthentication().enforce_csrf(request)
        serializer = TokenRefreshSerializer(data={"refresh": refresh})
        serializer.is_valid(raise_exception=True)
        tokens = serializer.validated_data
        response = Response({"detail": "Session refreshed."})
        set_auth_cookies(response, access=tokens["access"], refresh=tokens.get("refresh"))
        return response


class DesktopTokenRefreshView(TokenRefreshView):
    pass


class SessionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"authenticated": True})
