import re
from pathlib import PurePath

from django.db import transaction
from rest_framework import serializers

from audit.services import record_audit_event
from employee_documents.models import EmployeeDocument, EmployeeDocumentRetentionPolicy
from organizations.models import OrganizationMembership
from people.models import Employee


MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
ADMIN_ROLES = {OrganizationMembership.Role.COMPANY_ADMIN, OrganizationMembership.Role.HR_ADMIN}


class EmployeeDocumentSerializer(serializers.ModelSerializer):
    employee_id = serializers.PrimaryKeyRelatedField(
        source="employee", queryset=Employee.objects.none(), required=False,
    )
    employee_name = serializers.SerializerMethodField()
    employee_code = serializers.CharField(source="employee.employee_code", read_only=True)
    is_mine = serializers.SerializerMethodField()
    file = serializers.FileField(write_only=True, required=True)

    class Meta:
        model = EmployeeDocument
        fields = ("id", "title", "category", "employee_id", "employee_name", "employee_code", "is_mine", "file", "file_size", "created_at")
        read_only_fields = ("id", "employee_name", "employee_code", "is_mine", "file_size", "created_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        organization = self.context.get("organization")
        if organization:
            self.fields["employee_id"].queryset = Employee.objects.filter(organization=organization, status=Employee.Status.ACTIVE)

    def get_employee_name(self, document):
        user = document.employee.user
        return user.get_full_name() or user.email

    def get_is_mine(self, document):
        return document.employee.user_id == self.context["request"].user.id

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a document title.")
        return value

    def validate_file(self, uploaded_file):
        if uploaded_file.size > MAX_DOCUMENT_BYTES:
            raise serializers.ValidationError("PDF files must be 10 MB or smaller.")
        if PurePath(uploaded_file.name).suffix.lower() != ".pdf":
            raise serializers.ValidationError("Upload a PDF file.")
        header = uploaded_file.read(5)
        uploaded_file.seek(0)
        if header != b"%PDF-":
            raise serializers.ValidationError("The uploaded file does not contain a valid PDF header.")
        return uploaded_file

    def validate(self, attrs):
        request = self.context["request"]
        membership = self.context["membership"]
        organization = self.context["organization"]
        supplied_employee = attrs.get("employee")
        if membership.role == OrganizationMembership.Role.EMPLOYEE:
            try:
                own_profile = Employee.objects.get(organization=organization, user=request.user, status=Employee.Status.ACTIVE)
            except Employee.DoesNotExist:
                raise serializers.ValidationError({"detail": "An active employee profile is required."}) from None
            if supplied_employee and supplied_employee.id != own_profile.id:
                raise serializers.ValidationError({"employee_id": "Employees can upload documents only to their own profile."})
            attrs["employee"] = own_profile
        elif membership.role in ADMIN_ROLES | {OrganizationMembership.Role.MANAGER}:
            if not supplied_employee:
                raise serializers.ValidationError({"employee_id": "Choose the employee this document belongs to."})
        else:
            raise serializers.ValidationError({"detail": "Your organization role cannot access employee documents."})
        if attrs["employee"].organization_id != organization.id:
            raise serializers.ValidationError({"employee_id": "Choose an employee in this organization."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        uploaded_file = validated_data.pop("file")
        original_filename = PurePath(uploaded_file.name.replace("\\", "/")).name
        original_filename = re.sub(r"[\x00-\x1f\x7f]", "", original_filename)[:180] or "employee-document.pdf"
        document = EmployeeDocument.objects.create(
            organization=self.context["organization"],
            uploaded_by=self.context["request"].user,
            original_filename=original_filename,
            file_size=uploaded_file.size,
            file=uploaded_file,
            **validated_data,
        )
        record_audit_event(
            organization=document.organization,
            actor=document.uploaded_by,
            action="employee_document.uploaded",
            target_type="EmployeeDocument",
            target_id=document.id,
            metadata={"employee_id": str(document.employee_id)},
        )
        return document


class EmployeeDocumentRetentionPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeDocumentRetentionPolicy
        fields = ("retention_days", "updated_at")
        read_only_fields = ("updated_at",)
