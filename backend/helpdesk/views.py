from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.views import APIView

from audit.services import record_audit_event
from helpdesk.models import HelpdeskSlaPolicy, SupportTicket, TicketAttachment
from helpdesk.serializers import HelpdeskSlaPolicySerializer, SupportTicketSerializer, TicketAttachmentSerializer, TicketMessageCreateSerializer, TicketMessageSerializer, TicketStatusSerializer
from organizations.models import Organization, OrganizationMembership
from people.permissions import managed_teams_for


MANAGEMENT_ROLES = {
    OrganizationMembership.Role.COMPANY_ADMIN,
    OrganizationMembership.Role.HR_ADMIN,
    OrganizationMembership.Role.MANAGER,
    OrganizationMembership.Role.TEAM_LEAD,
}
LEAD_ROLES = {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.TEAM_LEAD}


class HelpdeskMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(
            Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE
        )
        try:
            self.membership = OrganizationMembership.objects.get(
                organization=self.organization, user=request.user, is_active=True
            )
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None

    def get_queryset(self):
        tickets = SupportTicket.objects.filter(organization=self.organization).select_related(
            "requester__user", "organization"
        ).prefetch_related("messages__author", "attachments")
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            return tickets.filter(requester__user=self.request.user)
        if self.membership.role in LEAD_ROLES:
            return tickets.filter(
                Q(requester__user=self.request.user)
                | Q(requester__team_memberships__team__in=managed_teams_for(self.request.user))
            ).distinct()
        return tickets

    def get_serializer_context(self):
        return {"request": self.request, "view": self, "organization": self.organization, "membership": self.membership}


class HelpdeskTicketListCreateView(HelpdeskMixin, generics.ListCreateAPIView):
    serializer_class = SupportTicketSerializer

    def get_queryset(self):
        return super().get_queryset()


class HelpdeskTicketDetailView(HelpdeskMixin, APIView):
    def get(self, request, organization_id, ticket_id):
        ticket = get_object_or_404(self.get_queryset(), id=ticket_id)
        return Response(SupportTicketSerializer(ticket, context=self.get_serializer_context()).data)

    def patch(self, request, organization_id, ticket_id):
        if self.membership.role not in MANAGEMENT_ROLES:
            raise PermissionDenied("Only management roles can update ticket status.")
        ticket = get_object_or_404(self.get_queryset(), id=ticket_id)
        serializer = TicketStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        next_status = serializer.validated_data["status"]
        if next_status != ticket.status:
            ticket.status = next_status
            ticket.resolved_at = timezone.now() if next_status == SupportTicket.Status.RESOLVED else None
            ticket.save(update_fields=["status", "resolved_at", "updated_at"])
            record_audit_event(
                organization=self.organization, actor=request.user, action="helpdesk.ticket_status_changed",
                target_type="SupportTicket", target_id=ticket.id, metadata={"status": ticket.status},
            )
        return Response(SupportTicketSerializer(ticket, context=self.get_serializer_context()).data)


class HelpdeskSlaPolicyView(HelpdeskMixin, APIView):
    def get(self, request, organization_id):
        policy = HelpdeskSlaPolicy.objects.filter(organization=self.organization).first()
        return Response(HelpdeskSlaPolicySerializer(policy).data if policy else None)

    def put(self, request, organization_id):
        if self.membership.role not in (OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN):
            raise PermissionDenied("Only Company Admin and HR Admin can configure helpdesk SLA.")
        policy = HelpdeskSlaPolicy.objects.filter(organization=self.organization).first()
        serializer = HelpdeskSlaPolicySerializer(policy, data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = serializer.save(organization=self.organization)
        record_audit_event(organization=self.organization, actor=request.user, action="helpdesk.sla_updated", target_type="HelpdeskSlaPolicy", target_id=self.organization.id)
        return Response(HelpdeskSlaPolicySerializer(policy).data)


class HelpdeskTicketMessageListCreateView(HelpdeskMixin, generics.ListCreateAPIView):
    serializer_class = TicketMessageSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.ticket = get_object_or_404(HelpdeskMixin.get_queryset(self), id=self.kwargs["ticket_id"])

    def get_queryset(self):
        return self.ticket.messages.select_related("author")

    def get_serializer_class(self):
        return TicketMessageCreateSerializer if self.request.method == "POST" else TicketMessageSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["ticket"] = self.ticket
        return context

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = serializer.save()
        return Response(TicketMessageSerializer(message).data, status=status.HTTP_201_CREATED)


class HelpdeskTicketAttachmentListCreateView(HelpdeskMixin, generics.ListCreateAPIView):
    serializer_class = TicketAttachmentSerializer
    parser_classes = [MultiPartParser, FormParser]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.ticket = get_object_or_404(HelpdeskMixin.get_queryset(self), id=self.kwargs["ticket_id"])

    def get_queryset(self):
        return self.ticket.attachments.all()

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["ticket"] = self.ticket
        return context


class HelpdeskTicketAttachmentDownloadView(HelpdeskMixin, APIView):
    def get(self, request, organization_id, ticket_id, attachment_id):
        ticket = get_object_or_404(HelpdeskMixin.get_queryset(self), id=ticket_id)
        attachment = get_object_or_404(TicketAttachment.objects.filter(ticket=ticket), id=attachment_id)
        try:
            attachment.file.open("rb")
        except (FileNotFoundError, OSError):
            raise NotFound("Attachment file is unavailable.") from None
        record_audit_event(organization=self.organization, actor=request.user, action="helpdesk.attachment_downloaded", target_type="SupportTicket", target_id=ticket.id, metadata={"attachment_id": str(attachment.id)})
        response = FileResponse(attachment.file, as_attachment=True, filename=attachment.safe_filename(), content_type="application/octet-stream")
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response
