from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone
from rest_framework import serializers

from audit.services import record_audit_event
from organizations.invitation_services import create_invitation
from organizations.models import Organization, OrganizationInvitation, OrganizationMembership
from organizations.services import create_organization
from people.models import Team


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
        membership = OrganizationMembership.objects.create(
            organization=self.context["organization"],
            user=user,
            **validated_data,
        )
        record_audit_event(
            organization=membership.organization,
            actor=self.context["request"].user,
            action="membership.created",
            target_type="OrganizationMembership",
            target_id=membership.id,
            metadata={"role": membership.role, "is_active": membership.is_active},
        )
        return membership

    @transaction.atomic
    def update(self, instance, validated_data):
        instance.role = validated_data.get("role", instance.role)
        instance.is_active = validated_data.get("is_active", instance.is_active)
        instance.save(update_fields=("role", "is_active", "updated_at"))
        record_audit_event(
            organization=instance.organization,
            actor=self.context["request"].user,
            action="membership.updated",
            target_type="OrganizationMembership",
            target_id=instance.id,
            metadata={"role": instance.role, "is_active": instance.is_active},
        )
        return instance


class OrganizationInvitationSerializer(serializers.ModelSerializer):
    team_id = serializers.UUIDField(source="team.id", read_only=True, allow_null=True)
    team_name = serializers.CharField(source="team.name", read_only=True, allow_null=True)
    status = serializers.SerializerMethodField()
    invitation_url = serializers.SerializerMethodField()
    email_delivery_ready = serializers.SerializerMethodField()

    class Meta:
        model = OrganizationInvitation
        fields = (
            "id", "email", "role", "team_id", "team_name", "designation", "status", "expires_at",
            "accepted_at", "cancelled_at", "send_count", "created_at", "invitation_url", "email_delivery_ready",
        )
        read_only_fields = fields

    def get_status(self, invitation):
        if invitation.accepted_at:
            return "ACCEPTED"
        if invitation.cancelled_at:
            return "CANCELLED"
        if invitation.expires_at <= timezone.now():
            return "EXPIRED"
        return "PENDING"

    def get_invitation_url(self, invitation):
        return getattr(invitation, "invitation_url", None)

    def get_email_delivery_ready(self, invitation):
        if settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":
            return False
        if settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend":
            return bool(settings.EMAIL_HOST and settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD)
        return True


class OrganizationInvitationCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=OrganizationMembership.Role.choices)
    team_id = serializers.UUIDField(required=False, allow_null=True)
    designation = serializers.CharField(max_length=120, required=False, allow_blank=True)

    def validate_email(self, value):
        return value.strip().casefold()

    def validate(self, attrs):
        view = self.context["view"]
        membership = view.membership
        role = attrs["role"]
        team_id = attrs.get("team_id")
        if membership.role == OrganizationMembership.Role.MANAGER and role not in {
            OrganizationMembership.Role.HR_ADMIN,
            OrganizationMembership.Role.TEAM_LEAD,
            OrganizationMembership.Role.EMPLOYEE,
        }:
            raise serializers.ValidationError({"role": "Managers can invite HR admins, team leads, and employees."})
        if membership.role == OrganizationMembership.Role.TEAM_LEAD and role != OrganizationMembership.Role.EMPLOYEE:
            raise serializers.ValidationError({"role": "Team leads can invite employees only."})
        if membership.role == OrganizationMembership.Role.HR_ADMIN and role in {
            OrganizationMembership.Role.COMPANY_ADMIN,
            OrganizationMembership.Role.MANAGER,
        }:
            raise serializers.ValidationError({"role": "Only a company admin can invite company admins or managers."})
        if (
            membership.role == OrganizationMembership.Role.HR_ADMIN
            and role == OrganizationMembership.Role.COMPANY_ADMIN
        ):
            raise serializers.ValidationError({"role": "Only a company admin can invite another company admin."})

        team = None
        team_required = role in {
            OrganizationMembership.Role.MANAGER,
            OrganizationMembership.Role.TEAM_LEAD,
            OrganizationMembership.Role.EMPLOYEE,
        }
        if team_required and not team_id:
            raise serializers.ValidationError({"team_id": "Choose a team for this role."})
        if role in {OrganizationMembership.Role.HR_ADMIN, OrganizationMembership.Role.COMPANY_ADMIN} and team_id:
            raise serializers.ValidationError({"team_id": "Organization administrators do not use a team assignment."})
        if team_id:
            team = Team.objects.filter(id=team_id, organization=view.organization).select_related("manager").first()
            if team is None:
                raise serializers.ValidationError({"team_id": "Choose a team in this organization."})
            if membership.role in {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD} and team.id not in view.managed_team_ids:
                raise serializers.ValidationError({"team_id": "Choose one of your managed teams."})
            if role == OrganizationMembership.Role.MANAGER and team.manager_id:
                raise serializers.ValidationError({"team_id": "Choose a team without a manager."})
            if role == OrganizationMembership.Role.TEAM_LEAD and team.team_lead_id:
                raise serializers.ValidationError({"team_id": "This team already has a team lead."})
        attrs["team"] = team
        return attrs

    def create(self, validated_data):
        view = self.context["view"]
        return create_invitation(
            organization=view.organization,
            actor=view.request.user,
            email=validated_data["email"],
            role=validated_data["role"],
            team=validated_data.get("team"),
            designation=validated_data.get("designation", ""),
        )


class InvitationAcceptSerializer(serializers.Serializer):
    token = serializers.CharField(trim_whitespace=False, write_only=True)
    password = serializers.CharField(required=False, allow_blank=False, trim_whitespace=False, write_only=True)


def organizations_for_user(user):
    membership_query = OrganizationMembership.objects.filter(user=user, is_active=True).only("role", "organization_id")
    return Organization.objects.filter(
        memberships__user=user,
        memberships__is_active=True,
        status=Organization.Status.ACTIVE,
    ).prefetch_related(
        Prefetch("memberships", queryset=membership_query, to_attr="requester_memberships")
    ).distinct()
