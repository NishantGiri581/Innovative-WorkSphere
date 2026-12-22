import csv
import io
from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from organizations.models import OrganizationMembership
from people.models import Department, Employee


CSV_COLUMNS = {"email", "employee_code", "designation", "joining_date", "department_code"}
MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 1000


def _read_csv(uploaded_file):
    if uploaded_file.size > MAX_IMPORT_BYTES:
        raise ValidationError({"file": "CSV file must be 2 MB or smaller."})
    try:
        content = uploaded_file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError({"file": "CSV file must use UTF-8 encoding."}) from None

    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames is None or not CSV_COLUMNS.issubset({header.strip() for header in reader.fieldnames}):
        required = ", ".join(sorted(CSV_COLUMNS))
        raise ValidationError({"file": f"CSV must include these columns: {required}."})
    rows = list(reader)
    if not rows:
        raise ValidationError({"file": "CSV must contain at least one employee row."})
    if len(rows) > MAX_IMPORT_ROWS:
        raise ValidationError({"file": f"CSV cannot contain more than {MAX_IMPORT_ROWS} employee rows."})
    return rows


def _validate_row(row, row_number, organization, seen_emails, seen_codes):
    errors = {}
    email = (row.get("email") or "").strip().casefold()
    employee_code = (row.get("employee_code") or "").strip().upper()
    designation = (row.get("designation") or "").strip()
    joining_date_value = (row.get("joining_date") or "").strip()
    department_code = (row.get("department_code") or "").strip().upper()

    if not email:
        errors["email"] = "Email is required."
    elif email in seen_emails:
        errors["email"] = "Email is duplicated in the CSV."
    else:
        seen_emails.add(email)

    if not employee_code:
        errors["employee_code"] = "Employee code is required."
    elif employee_code in seen_codes:
        errors["employee_code"] = "Employee code is duplicated in the CSV."
    elif Employee.objects.filter(organization=organization, employee_code__iexact=employee_code).exists():
        errors["employee_code"] = "Employee code is already in use."
    else:
        seen_codes.add(employee_code)

    user = get_user_model().objects.filter(email__iexact=email).first() if email else None
    if email and (user is None or not user.is_active or not user.is_email_verified):
        errors["email"] = "A verified active account with this email is required."
    elif user and Employee.objects.filter(organization=organization, user=user).exists():
        errors["email"] = "User already has an employee profile in this organization."
    elif user:
        membership = OrganizationMembership.objects.filter(organization=organization, user=user).first()
        if membership and not membership.is_active:
            errors["email"] = "Reactivate this organization's membership before importing the employee."

    parsed_date = None
    if joining_date_value:
        try:
            parsed_date = date.fromisoformat(joining_date_value)
        except ValueError:
            errors["joining_date"] = "Use an ISO date in YYYY-MM-DD format."

    department = None
    if department_code:
        department = Department.objects.filter(
            organization=organization,
            code__iexact=department_code,
        ).first()
        if department is None:
            errors["department_code"] = "Department code does not exist in this organization."

    if errors:
        return None, {"row": row_number, "errors": errors}
    return {
        "user": user,
        "employee_code": employee_code,
        "designation": designation,
        "joining_date": parsed_date,
        "department": department,
    }, None


@transaction.atomic
def import_employees_from_csv(*, organization, uploaded_file):
    rows = _read_csv(uploaded_file)
    validated_rows = []
    row_errors = []
    seen_emails = set()
    seen_codes = set()

    for row_number, row in enumerate(rows, start=2):
        values, error = _validate_row(row, row_number, organization, seen_emails, seen_codes)
        if error:
            row_errors.append(error)
        else:
            validated_rows.append(values)
    if row_errors:
        raise ValidationError({"rows": row_errors})

    created = []
    try:
        for values in validated_rows:
            OrganizationMembership.objects.get_or_create(
                organization=organization,
                user=values["user"],
                defaults={"role": OrganizationMembership.Role.EMPLOYEE, "is_active": True},
            )
            created.append(Employee.objects.create(organization=organization, **values))
    except IntegrityError:
        raise ValidationError({"file": "A membership or employee row changed while this import was running. Retry after review."}) from None
    return created
