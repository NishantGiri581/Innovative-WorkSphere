import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import Throttled, ValidationError

from audit.services import record_audit_event
from organizations.models import Organization, OrganizationInvitation, OrganizationMembership
from people.models import Employee, TeamMembership


INVITATION_LIFETIME = timedelta(days=7)
INVITATION_RESEND_COOLDOWN = timedelta(minutes=1)
INVITATION_SEND_LIMIT = 5
INVITATION_SEND_WINDOW = timedelta(hours=24)


def _digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _send_invitation(invitation, token):
    invitation_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/accept-invitation#token={token}"
    invitation.invitation_url = invitation_url
    # Console email backends write the complete message, including the bearer
    # invitation token, to runtime logs. Keep the usable link in the response
    # instead and never expose that token through production logs.
    if settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":
        return False
    send_mail(
        subject=f"Invitation to join {invitation.organization.name}",
        message=(
            f"You have been invited to join {invitation.organization.name} as "
            f"{invitation.get_role_display()}. This invitation expires on "
            f"{invitation.expires_at.isoformat()}. Accept it here: {invitation_url}"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invitation.email],
        fail_silently=False,
    )
    return True


@transaction.atomic
def create_invitation(*, organization, actor, email, role, team, designation=""):
    Organization.objects.select_for_update().get(pk=organization.pk)
    now = timezone.now()
    OrganizationInvitation.objects.filter(
        organization=organization,
        email__iexact=email,
        accepted_at__isnull=True,
        cancelled_at__isnull=True,
        expires_at__lte=now,
    ).update(cancelled_at=now, token_digest="", updated_at=now)

    if OrganizationInvitation.objects.filter(
        organization=organization,
        email__iexact=email,
        accepted_at__isnull=True,
        cancelled_at__isnull=True,
        expires_at__gt=now,
    ).exists():
        raise ValidationError({"email": "An active invitation already exists for this email."})

    invited_user = get_user_model().objects.filter(email__iexact=email).first()
    if invited_user and OrganizationMembership.objects.filter(organization=organization, user=invited_user).exists():
        raise ValidationError({"email": "This account already has an organization membership."})

    token = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation.objects.create(
        organization=organization,
        email=email.casefold(),
        role=role,
        team=team,
        designation=designation.strip(),
        created_by=actor,
        token_digest=_digest(token),
        expires_at=now + INVITATION_LIFETIME,
        last_sent_at=now,
    )
    record_audit_event(
        organization=organization,
        actor=actor,
        action="invitation.created",
        target_type="OrganizationInvitation",
        target_id=invitation.id,
        metadata={"role": role, "team_id": str(team.id) if team else None},
    )
    _send_invitation(invitation, token)
    return invitation


@transaction.atomic
def resend_invitation(*, invitation, actor):
    invitation = OrganizationInvitation.objects.select_for_update(of=("self",)).select_related(
        "organization", "team"
    ).get(pk=invitation.pk)
    now = timezone.now()
    if invitation.accepted_at or invitation.cancelled_at or invitation.expires_at <= now:
        raise ValidationError("Only active, unexpired invitations can be resent.")
    if invitation.last_sent_at + INVITATION_RESEND_COOLDOWN > now:
        raise Throttled(detail="Wait one minute before resending this invitation.")
    if invitation.created_at + INVITATION_SEND_WINDOW > now and invitation.send_count >= INVITATION_SEND_LIMIT:
        raise Throttled(detail="This invitation reached its daily resend limit.")

    token = secrets.token_urlsafe(32)
    invitation.token_digest = _digest(token)
    invitation.last_sent_at = now
    invitation.send_count = invitation.send_count + 1 if invitation.created_at + INVITATION_SEND_WINDOW > now else 1
    invitation.save(update_fields=("token_digest", "last_sent_at", "send_count", "updated_at"))
    record_audit_event(
        organization=invitation.organization,
        actor=actor,
        action="invitation.resent",
        target_type="OrganizationInvitation",
        target_id=invitation.id,
        metadata={"send_count": invitation.send_count},
    )
    _send_invitation(invitation, token)
    return invitation


@transaction.atomic
def cancel_invitation(*, invitation, actor):
    invitation = OrganizationInvitation.objects.select_for_update().select_related("organization").get(pk=invitation.pk)
    if invitation.accepted_at:
        raise ValidationError("An accepted invitation cannot be cancelled.")
    if invitation.cancelled_at:
        return invitation
    invitation.cancelled_at = timezone.now()
    invitation.token_digest = ""
    invitation.save(update_fields=("cancelled_at", "token_digest", "updated_at"))
    record_audit_event(
        organization=invitation.organization,
        actor=actor,
        action="invitation.cancelled",
        target_type="OrganizationInvitation",
        target_id=invitation.id,
        metadata={"role": invitation.role},
    )
    return invitation


@transaction.atomic
def accept_invitation(*, token, password=None):
    if not token:
        raise ValidationError({"token": "A valid invitation token is required."})
    invitation = OrganizationInvitation.objects.select_for_update(of=("self",)).select_related(
        "organization", "team"
    ).filter(token_digest=_digest(token)).first()
    now = timezone.now()
    if (
        invitation is None
        or invitation.accepted_at
        or invitation.cancelled_at
        or invitation.expires_at <= now
        or invitation.organization.status != Organization.Status.ACTIVE
    ):
        raise ValidationError({"token": "This invitation is invalid, expired, or already used."})

    user_model = get_user_model()
    user = user_model.objects.select_for_update().filter(email__iexact=invitation.email).first()
    is_new_user = user is None
    if is_new_user:
        if not password:
            raise ValidationError({"password": "Create a password to activate this invited account."})
        try:
            validate_password(password)
        except DjangoValidationError as error:
            raise ValidationError({"password": error.messages}) from None
        user = user_model(email=invitation.email, is_active=True, is_email_verified=True)
        user.set_password(password)
        user.save()
    else:
        if OrganizationMembership.objects.filter(organization=invitation.organization, user=user).exists():
            raise ValidationError({"token": "This account already belongs to the organization."})
        if not user.is_active or not user.is_email_verified:
            user.is_active = True
            user.is_email_verified = True
            user.save(update_fields=("is_active", "is_email_verified"))

    Organization.objects.select_for_update().get(pk=invitation.organization_id)
    membership = OrganizationMembership.objects.create(
        organization=invitation.organization, user=user, role=invitation.role, is_active=True
    )
    employee_number = 1
    while Employee.objects.filter(
        organization=invitation.organization,
        employee_code__iexact=f"EMP-{employee_number:04d}",
    ).exists():
        employee_number += 1
    employee = Employee.objects.create(
        organization=invitation.organization,
        user=user,
        employee_code=f"EMP-{employee_number:04d}",
        designation=invitation.designation,
    )
    if invitation.team_id:
        TeamMembership.objects.create(team=invitation.team, employee=employee)
        if invitation.role == OrganizationMembership.Role.MANAGER:
            invitation.team.manager = employee
            invitation.team.save(update_fields=("manager", "updated_at"))
        elif invitation.role == OrganizationMembership.Role.TEAM_LEAD:
            invitation.team.team_lead = employee
            invitation.team.save(update_fields=("team_lead", "updated_at"))

    record_audit_event(
        organization=invitation.organization,
        actor=user,
        action="membership.created",
        target_type="OrganizationMembership",
        target_id=membership.id,
        metadata={"role": membership.role, "is_active": True, "invitation_id": str(invitation.id)},
    )
    record_audit_event(
        organization=invitation.organization,
        actor=user,
        action="employee.created",
        target_type="Employee",
        target_id=employee.id,
        metadata={"status": employee.status, "invitation_id": str(invitation.id)},
    )
    if invitation.team_id:
        team_membership = TeamMembership.objects.get(team=invitation.team, employee=employee)
        record_audit_event(
            organization=invitation.organization,
            actor=user,
            action="team.employee_added",
            target_type="TeamMembership",
            target_id=team_membership.id,
            metadata={"team_id": str(invitation.team_id)},
        )
    invitation.accepted_at = now
    invitation.token_digest = ""
    invitation.save(update_fields=("accepted_at", "token_digest", "updated_at"))
    return invitation, user, employee, is_new_user
