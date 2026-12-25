from django.db import transaction
from django.utils.text import slugify

from audit.services import record_audit_event
from organizations.models import Organization, OrganizationMembership


@transaction.atomic
def create_organization(*, user, name, timezone):
    base_slug = slugify(name)
    slug = base_slug
    suffix = 2
    while Organization.objects.filter(slug=slug).exists():
        slug = f"{base_slug}-{suffix}"
        suffix += 1

    organization = Organization.objects.create(name=name, slug=slug, timezone=timezone)
    membership = OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=OrganizationMembership.Role.COMPANY_ADMIN,
    )
    record_audit_event(
        organization=organization,
        actor=user,
        action="organization.created",
        target_type="Organization",
        target_id=organization.id,
        metadata={"timezone": organization.timezone},
    )
    record_audit_event(
        organization=organization,
        actor=user,
        action="membership.created",
        target_type="OrganizationMembership",
        target_id=membership.id,
        metadata={"role": membership.role, "is_active": membership.is_active},
    )
    return organization, membership
