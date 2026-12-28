from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record_audit_event
from employee_documents.models import EmployeeDocument, EmployeeDocumentRetentionPolicy
from employee_documents.serializers import ADMIN_ROLES, EmployeeDocumentRetentionPolicySerializer, EmployeeDocumentSerializer
from organizations.models import Organization, OrganizationMembership


class PrivateDocumentMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(Organization, id=self.kwargs["organization_id"], status=Organization.Status.ACTIVE)
        try:
            self.membership = OrganizationMembership.objects.get(organization=self.organization, user=request.user, is_active=True)
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None

    def get_document_queryset(self):
        documents = EmployeeDocument.objects.filter(organization=self.organization).select_related("employee__user")
        if self.membership.role in ADMIN_ROLES | {OrganizationMembership.Role.MANAGER}:
            return documents
        if self.membership.role == OrganizationMembership.Role.EMPLOYEE:
            return documents.filter(employee__user=self.request.user)
        return documents.none()

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context.update({"organization": self.organization, "membership": self.membership})
        return context


class EmployeeDocumentListCreateView(PrivateDocumentMixin, generics.ListCreateAPIView):
    serializer_class = EmployeeDocumentSerializer
    parser_classes = []

    def get_parsers(self):
        from rest_framework.parsers import FormParser, MultiPartParser
        return [MultiPartParser(), FormParser()]

    def get_queryset(self):
        if self.membership.role not in ADMIN_ROLES | {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.EMPLOYEE}:
            raise PermissionDenied("Your organization role cannot access employee documents.")
        return self.get_document_queryset()

    def create(self, request, *args, **kwargs):
        # Reject unauthorized roles before parsing or validating potentially
        # sensitive multipart document contents.
        if self.membership.role not in ADMIN_ROLES | {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.EMPLOYEE}:
            raise PermissionDenied("Your organization role cannot access employee documents.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        if self.membership.role not in ADMIN_ROLES | {OrganizationMembership.Role.MANAGER, OrganizationMembership.Role.EMPLOYEE}:
            raise PermissionDenied("Your organization role cannot access employee documents.")
        document = serializer.save()
        from automation.models import AutomationRule
        from automation.services import execute_resource_event
        execute_resource_event(
            organization=self.organization,
            trigger=AutomationRule.Trigger.DOCUMENT_UPLOADED,
            source_event_key=f"employee-document-uploaded:{document.id}",
            event_label="Employee document uploaded",
            employee=document.employee,
        )


class EmployeeDocumentDetailView(PrivateDocumentMixin, APIView):
    def delete(self, request, organization_id, document_id):
        document = get_object_or_404(self.get_document_queryset(), id=document_id)
        file_name = document.file.name
        with transaction.atomic():
            record_audit_event(
                organization=self.organization,
                actor=request.user,
                action="employee_document.deleted",
                target_type="EmployeeDocument",
                target_id=document.id,
                metadata={"employee_id": str(document.employee_id)},
            )
            document.delete()
            transaction.on_commit(lambda: document.file.storage.delete(file_name))
        return Response(status=status.HTTP_204_NO_CONTENT)


class EmployeeDocumentDownloadView(PrivateDocumentMixin, APIView):
    def get(self, request, organization_id, document_id):
        document = get_object_or_404(self.get_document_queryset(), id=document_id)
        try:
            document.file.open("rb")
        except (FileNotFoundError, OSError):
            raise NotFound("Document file is unavailable.") from None
        record_audit_event(
            organization=self.organization,
            actor=request.user,
            action="employee_document.downloaded",
            target_type="EmployeeDocument",
            target_id=document.id,
            metadata={"employee_id": str(document.employee_id)},
        )
        response = FileResponse(
            document.file,
            as_attachment=True,
            filename=document.safe_filename(),
            content_type="application/pdf",
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


class EmployeeDocumentRetentionPolicyView(PrivateDocumentMixin, APIView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.membership.role not in ADMIN_ROLES:
            raise PermissionDenied("Only Company Admin and HR Admin can configure document retention.")

    def get(self, request, organization_id):
        policy = EmployeeDocumentRetentionPolicy.objects.filter(organization=self.organization).first()
        return Response(EmployeeDocumentRetentionPolicySerializer(policy).data if policy else {"enabled": False})

    def put(self, request, organization_id):
        policy = EmployeeDocumentRetentionPolicy.objects.filter(organization=self.organization).first()
        serializer = EmployeeDocumentRetentionPolicySerializer(policy, data=request.data)
        serializer.is_valid(raise_exception=True)
        saved = serializer.save(organization=self.organization, updated_by=request.user)
        record_audit_event(
            organization=self.organization, actor=request.user, action="employee_document.retention_updated",
            target_type="EmployeeDocumentRetentionPolicy", target_id=self.organization.id,
            metadata={"retention_days": saved.retention_days},
        )
        return Response(EmployeeDocumentRetentionPolicySerializer(saved).data)

    def delete(self, request, organization_id):
        policy = EmployeeDocumentRetentionPolicy.objects.filter(organization=self.organization).first()
        if policy:
            record_audit_event(
                organization=self.organization, actor=request.user, action="employee_document.retention_disabled",
                target_type="EmployeeDocumentRetentionPolicy", target_id=self.organization.id,
            )
            policy.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
