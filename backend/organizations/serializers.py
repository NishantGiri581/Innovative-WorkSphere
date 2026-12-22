from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Prefetch
from rest_framework import serializers

from organizations.models import Organization, OrganizationMembership
from organizations.services import create_organization


class OrganizationSerializer(serializers.ModelSerializer):
    membership_role = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = ("id", "name", "slug", "timezone", "status", "membership_role", "created_at")
        read_only_fields = ("id", "slug", "status", "membership_role", "created_at")

    def validate_name(self, value):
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

    def create(self, validated_data):
        organization, _ = create_organization(user=self.context["request"].user, **validated_data)
        return organization

    def get_membership_role(self, organization):
        prefetched = getattr(organization, "requester_memberships", None)
        if prefetched is not None:
            return prefetched[0].role if prefetched else None
        membership = OrganizationMembership.objects.filter(
            organization=organization,
            user=self.context["request"].user,
            is_active=True,
        ).first()
        return membership.role if membership else None


class OrganizationMembershipSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    user_id = serializers.UUIDField(source="user.id", read_only=True)
    email = serializers.EmailField(required=False)
    role = serializers.ChoiceField(choices=OrganizationMembership.Role.choices)
    is_active = serializers.BooleanField(required=False, default=True)

    def to_representation(self, instance):
        return {
            "id": str(instance.id),
            "user_id": str(instance.user_id),
            "email": instance.user.email,
            "role": instance.role,
            "is_active": instance.is_active,
            "created_at": instance.created_at,
        }

    def validate_email(self, value):
        user = get_user_model().objects.filter(email__iexact=value.strip()).first()
        if user is None:
            raise serializers.ValidationError("Register the account before adding it to an organization.")
        if not user.is_active or not user.is_email_verified:
            raise serializers.ValidationError("Verify the account email before adding it to an organization.")
        if OrganizationMembership.objects.filter(
            organization=self.context["organization"],
            user=user,
        ).exists():
            raise serializers.ValidationError("User already has a membership in this organization.")
        return user

    def validate(self, attrs):
        if self.instance and "email" in attrs:
            raise serializers.ValidationError({"email": "Membership email cannot be changed."})
        role = attrs.get("role", self.instance.role if self.instance else None)
        is_active = attrs.get("is_active", self.instance.is_active if self.instance else True)
        is_last_admin = (
            self.instance is not None
            and self.instance.role == OrganizationMembership.Role.COMPANY_ADMIN
            and self.instance.is_active
            and (role != OrganizationMembership.Role.COMPANY_ADMIN or not is_active)
            and not OrganizationMembership.objects.filter(
                organization=self.instance.organization,
                role=OrganizationMembership.Role.COMPANY_ADMIN,
                is_active=True,
            ).exclude(id=self.instance.id).exists()
        )
        if is_last_admin:
            raise serializers.ValidationError("An organization must keep at least one active company admin.")
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        user = validated_data.pop("email", None)
        if user is None:
            raise serializers.ValidationError({"email": "An existing account email is required."})
        return OrganizationMembership.objects.create(
            organization=self.context["organization"],
            user=user,
            **validated_data,
        )

    @transaction.atomic
    def update(self, instance, validated_data):
        instance.role = validated_data.get("role", instance.role)
        instance.is_active = validated_data.get("is_active", instance.is_active)
        instance.save(update_fields=("role", "is_active", "updated_at"))
        return instance


def organizations_for_user(user):
    membership_query = OrganizationMembership.objects.filter(user=user, is_active=True).only("role", "organization_id")
    return Organization.objects.filter(
        memberships__user=user,
        memberships__is_active=True,
        status=Organization.Status.ACTIVE,
    ).prefetch_related(
        Prefetch("memberships", queryset=membership_query, to_attr="requester_memberships")
    ).distinct()
