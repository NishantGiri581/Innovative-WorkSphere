from django.db import transaction
from datetime import timedelta
import re
from pathlib import PurePath
from django.utils import timezone
from rest_framework import serializers

from audit.services import record_audit_event
from helpdesk.models import HelpdeskSlaPolicy, SupportTicket, TicketAttachment, TicketMessage
from organizations.models import OrganizationMembership
from people.models import Employee


class TicketMessageSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.get_full_name", read_only=True)

    class Meta:
        model = TicketMessage
        fields = ("id", "author_name", "body", "created_at")
        read_only_fields = fields


class TicketAttachmentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)

    class Meta:
        model = TicketAttachment
        fields = ("id", "file", "original_filename", "file_size", "created_at")
        read_only_fields = ("id", "original_filename", "file_size", "created_at")

    def validate_file(self, uploaded_file):
        if uploaded_file.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Attachments must be 10 MB or smaller.")
        suffix = PurePath(uploaded_file.name).suffix.lower()
        if suffix not in {".pdf", ".png", ".jpg", ".jpeg"}:
            raise serializers.ValidationError("Attach a PDF, PNG or JPEG file.")
        header = uploaded_file.read(8)
        uploaded_file.seek(0)
        valid = (suffix == ".pdf" and header.startswith(b"%PDF-")) or (suffix == ".png" and header.startswith(b"\x89PNG\r\n\x1a\n")) or (suffix in {".jpg", ".jpeg"} and header.startswith(b"\xff\xd8\xff"))
        if not valid:
            raise serializers.ValidationError("The attachment contents do not match the file type.")
        return uploaded_file

    def create(self, validated_data):
        uploaded_file = validated_data.pop("file")
        filename = re.sub(r"[\x00-\x1f\x7f]", "", PurePath(uploaded_file.name.replace("\\", "/")).name)[:180] or "attachment"
        attachment = TicketAttachment.objects.create(ticket=self.context["ticket"], uploaded_by=self.context["request"].user, original_filename=filename, file_size=uploaded_file.size, file=uploaded_file)
        record_audit_event(organization=attachment.ticket.organization, actor=attachment.uploaded_by, action="helpdesk.attachment_uploaded", target_type="SupportTicket", target_id=attachment.ticket_id, metadata={"attachment_id": str(attachment.id), "file_size": attachment.file_size})
        return attachment


class SupportTicketSerializer(serializers.ModelSerializer):
    requester_name = serializers.CharField(source="requester.user.get_full_name", read_only=True)
    requester_code = serializers.CharField(source="requester.employee_code", read_only=True)
    is_mine = serializers.SerializerMethodField()
    messages = TicketMessageSerializer(many=True, read_only=True)
    attachments = TicketAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = SupportTicket
        fields = ("id", "subject", "description", "status", "requester_name", "requester_code", "is_mine", "messages", "attachments", "first_response_due_at", "resolution_due_at", "first_responded_at", "resolved_at", "created_at", "updated_at")
        read_only_fields = ("id", "status", "requester_name", "requester_code", "is_mine", "messages", "first_response_due_at", "resolution_due_at", "first_responded_at", "resolved_at", "created_at", "updated_at")

    def validate_subject(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a ticket subject.")
        return value

    def validate_description(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Describe the issue before submitting the ticket.")
        return value

    def get_is_mine(self, ticket):
        return ticket.requester.user_id == self.context["request"].user.id

    @transaction.atomic
    def create(self, validated_data):
        user = self.context["request"].user
        try:
            requester = Employee.objects.get(
                organization=self.context["organization"], user=user, status=Employee.Status.ACTIVE
            )
        except Employee.DoesNotExist:
            raise serializers.ValidationError({"detail": "An active employee profile is required to open a ticket."}) from None
        organization = self.context["organization"]
        ticket = SupportTicket(organization=organization, requester=requester, **validated_data)
        try:
            policy = organization.helpdesk_sla_policy
        except HelpdeskSlaPolicy.DoesNotExist:
            policy = None
        if policy:
            ticket.first_response_due_at = timezone.now() + timedelta(hours=policy.first_response_hours)
            ticket.resolution_due_at = timezone.now() + timedelta(hours=policy.resolution_hours)
        ticket.save()
        record_audit_event(
            organization=ticket.organization, actor=user, action="helpdesk.ticket_created",
            target_type="SupportTicket", target_id=ticket.id,
            metadata={"requester_id": str(requester.id)},
        )
        return ticket


class TicketStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=SupportTicket.Status.choices)


class HelpdeskSlaPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = HelpdeskSlaPolicy
        fields = ("first_response_hours", "resolution_hours", "attachment_retention_days", "updated_at")
        read_only_fields = ("updated_at",)


class TicketMessageCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketMessage
        fields = ("body",)

    def validate_body(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a reply before sending it.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        ticket = self.context["ticket"]
        message = TicketMessage.objects.create(ticket=ticket, author=self.context["request"].user, **validated_data)
        membership = self.context["membership"]
        if membership.role != OrganizationMembership.Role.EMPLOYEE and ticket.first_responded_at is None:
            ticket.first_responded_at = message.created_at
            ticket.save(update_fields=["first_responded_at", "updated_at"])
        record_audit_event(
            organization=ticket.organization, actor=self.context["request"].user,
            action="helpdesk.message_added", target_type="SupportTicket", target_id=ticket.id,
            metadata={"message_id": str(message.id)},
        )
        return message
