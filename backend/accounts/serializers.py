from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth import get_user_model, password_validation
from django.db import transaction
from rest_framework import serializers

from organizations.serializers import OrganizationSerializer
from organizations.services import create_organization


class RegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128)
    organization_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    timezone = serializers.CharField(max_length=64, default="UTC")

    def validate_email(self, value):
        normalized = value.strip().casefold()
        if get_user_model().objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value

    def validate_organization_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Organization name cannot be blank.")
        return name

    def validate_timezone(self, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise serializers.ValidationError("Use a valid IANA timezone name.") from None
        return value

    @transaction.atomic
    def create(self, validated_data):
        user = get_user_model().objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            is_active=False,
            is_email_verified=False,
        )
        organization = None
        if validated_data.get("organization_name"):
            organization, membership = create_organization(
                user=user,
                name=validated_data["organization_name"],
                timezone=validated_data["timezone"],
            )
            organization.requester_memberships = [membership]
        return user, organization

    def to_representation(self, instance):
        user, organization = instance
        return {
            "user": {"id": str(user.id), "email": user.email},
            "organization": OrganizationSerializer(organization, context=self.context).data if organization else None,
        }


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(write_only=True, trim_whitespace=True)


class EmailVerificationSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=128)
    token = serializers.CharField(max_length=256)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=128)
    token = serializers.CharField(max_length=256)
    password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8, max_length=128)

    def validate_password(self, value):
        from django.contrib.auth import password_validation

        password_validation.validate_password(value)
        return value
