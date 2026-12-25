import csv
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from organizations.models import Organization, OrganizationMembership
from analytics.services import organization_summary
from tasks.models import Task
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


REPORT_ROLES = {
    OrganizationMembership.Role.COMPANY_ADMIN,
    OrganizationMembership.Role.HR_ADMIN,
    OrganizationMembership.Role.MANAGER,
    OrganizationMembership.Role.TEAM_LEAD,
}


class ReportQuerySerializer(serializers.Serializer):
    period_days = serializers.ChoiceField(choices=("7", "30", "90"), default="30")
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)
    department_id = serializers.UUIDField(required=False)
    team_id = serializers.UUIDField(required=False)
    employee_id = serializers.UUIDField(required=False)
    project_id = serializers.UUIDField(required=False)
    task_status = serializers.ChoiceField(choices=Task.Status.choices, required=False)

    def validate(self, attrs):
        start_date = attrs.get("start_date")
        end_date = attrs.get("end_date")
        if bool(start_date) != bool(end_date):
            raise serializers.ValidationError({"date_range": "Provide both start_date and end_date."})
        if start_date and start_date > end_date:
            raise serializers.ValidationError({"date_range": "start_date must be on or before end_date."})
        attrs["period_days"] = (
            (end_date - start_date).days + 1 if start_date else int(attrs["period_days"])
        )
        return attrs


def get_report_context(request, organization_id):
    organization = get_object_or_404(Organization, id=organization_id, status=Organization.Status.ACTIVE)
    try:
        membership = OrganizationMembership.objects.get(
            organization=organization, user=request.user, is_active=True
        )
    except OrganizationMembership.DoesNotExist:
        raise NotFound("Organization not found.") from None
    return organization, membership


def get_report_parameters(request):
    query = ReportQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    return query.validated_data


class OrganizationAnalyticsSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, organization_id):
        organization, membership = get_report_context(request, organization_id)
        parameters = get_report_parameters(request)
        report = organization_summary(
            organization=organization, membership=membership, user=request.user, **parameters
        )
        report["period_start"] = report["period_start"].isoformat()
        report["generated_at"] = timezone.now().isoformat()
        return Response(report)


class OrganizationAnalyticsExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, organization_id):
        organization, membership = get_report_context(request, organization_id)
        if membership.role not in REPORT_ROLES:
            raise PermissionDenied("You do not have permission to export team reports.")
        parameters = get_report_parameters(request)
        report = organization_summary(
            organization=organization, membership=membership, user=request.user, **parameters
        )

        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="worksphere-task-report-{report["period_days"]}-days.csv"'
        response["Cache-Control"] = "private, no-store"
        writer = csv.writer(response)
        writer.writerow(("Metric", "Value"))
        writer.writerow(("Period days", report["period_days"]))
        writer.writerow(("Start date", report["start_date"]))
        writer.writerow(("End date", report["end_date"]))
        writer.writerow(("Department filter ID", report["filters"]["department_id"] or "All"))
        writer.writerow(("Team filter ID", report["filters"]["team_id"] or "All"))
        writer.writerow(("Employee filter ID", report["filters"]["employee_id"] or "All"))
        writer.writerow(("Project filter ID", report["filters"]["project_id"] or "All"))
        writer.writerow(("Task status filter", report["filters"]["task_status"] or "All"))
        writer.writerow(("Employees in scope", report["people_count"]))
        writer.writerow(("Tasks created", report["total_tasks"]))
        writer.writerow(("Approved in period", report["completed_task_count"]))
        writer.writerow(("Pending approvals", report["pending_approvals"]))
        writer.writerow(("Overdue tasks", report["overdue_task_count"]))
        writer.writerow(("On-time approvals", report["on_time_completion_count"]))
        writer.writerow(("On-time completion rate (%)", "" if report["on_time_completion_rate"] is None else report["on_time_completion_rate"]))
        writer.writerow(("Review decisions", report["review_decision_count"]))
        writer.writerow(("Average review turnaround (hours)", "" if report["average_review_turnaround_hours"] is None else report["average_review_turnaround_hours"]))
        writer.writerow(("Rework requests", report["rework_count"]))
        writer.writerow(())
        writer.writerow(("Date", "Tasks created", "Tasks approved"))
        approved_by_day = {item["date"]: item["count"] for item in report["daily_completed_task_counts"]}
        for item in report["daily_task_counts"]:
            writer.writerow((item["date"], item["count"], approved_by_day.get(item["date"], 0)))
        return response


def build_xlsx_report(rows):
    spreadsheet_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    relationship_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package_relationship_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    content_type_ns = "http://schemas.openxmlformats.org/package/2006/content-types"
    ElementTree.register_namespace("", spreadsheet_ns)
    ElementTree.register_namespace("r", relationship_ns)

    sheet = ElementTree.Element(f"{{{spreadsheet_ns}}}worksheet")
    sheet_data = ElementTree.SubElement(sheet, f"{{{spreadsheet_ns}}}sheetData")
    for row_number, values in enumerate(rows, start=1):
        row = ElementTree.SubElement(sheet_data, f"{{{spreadsheet_ns}}}row", {"r": str(row_number)})
        for column_number, value in enumerate(values, start=1):
            letters = ""
            index = column_number
            while index:
                index, remainder = divmod(index - 1, 26)
                letters = chr(65 + remainder) + letters
            cell = ElementTree.SubElement(row, f"{{{spreadsheet_ns}}}c", {"r": f"{letters}{row_number}"})
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                cell.set("t", "n")
                ElementTree.SubElement(cell, f"{{{spreadsheet_ns}}}v").text = str(value)
            else:
                cell.set("t", "inlineStr")
                inline = ElementTree.SubElement(cell, f"{{{spreadsheet_ns}}}is")
                ElementTree.SubElement(inline, f"{{{spreadsheet_ns}}}t").text = "" if value is None else str(value)

    workbook = ElementTree.Element(f"{{{spreadsheet_ns}}}workbook")
    sheets = ElementTree.SubElement(workbook, f"{{{spreadsheet_ns}}}sheets")
    ElementTree.SubElement(sheets, f"{{{spreadsheet_ns}}}sheet", {"name": "Work report", "sheetId": "1", f"{{{relationship_ns}}}id": "rId1"})
    package_relationships = ElementTree.Element(f"{{{package_relationship_ns}}}Relationships")
    ElementTree.SubElement(package_relationships, f"{{{package_relationship_ns}}}Relationship", {
        "Id": "rId1", "Type": f"{relationship_ns}/worksheet", "Target": "worksheets/sheet1.xml",
    })
    root_relationships = ElementTree.Element(f"{{{package_relationship_ns}}}Relationships")
    ElementTree.SubElement(root_relationships, f"{{{package_relationship_ns}}}Relationship", {
        "Id": "rId1", "Type": f"{relationship_ns}/officeDocument", "Target": "xl/workbook.xml",
    })
    content_types = ElementTree.Element(f"{{{content_type_ns}}}Types")
    ElementTree.SubElement(content_types, f"{{{content_type_ns}}}Default", {"Extension": "rels", "ContentType": "application/vnd.openxmlformats-package.relationships+xml"})
    ElementTree.SubElement(content_types, f"{{{content_type_ns}}}Default", {"Extension": "xml", "ContentType": "application/xml"})
    ElementTree.SubElement(content_types, f"{{{content_type_ns}}}Override", {"PartName": "/xl/workbook.xml", "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"})
    ElementTree.SubElement(content_types, f"{{{content_type_ns}}}Override", {"PartName": "/xl/worksheets/sheet1.xml", "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"})

    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", ElementTree.tostring(content_types, encoding="utf-8", xml_declaration=True))
        archive.writestr("_rels/.rels", ElementTree.tostring(root_relationships, encoding="utf-8", xml_declaration=True))
        archive.writestr("xl/workbook.xml", ElementTree.tostring(workbook, encoding="utf-8", xml_declaration=True))
        archive.writestr("xl/_rels/workbook.xml.rels", ElementTree.tostring(package_relationships, encoding="utf-8", xml_declaration=True))
        archive.writestr("xl/worksheets/sheet1.xml", ElementTree.tostring(sheet, encoding="utf-8", xml_declaration=True))
    return output.getvalue()


class OrganizationAnalyticsExcelExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, organization_id):
        organization, membership = get_report_context(request, organization_id)
        if membership.role not in REPORT_ROLES:
            raise PermissionDenied("You do not have permission to export team reports.")
        parameters = get_report_parameters(request)
        report = organization_summary(
            organization=organization, membership=membership, user=request.user, **parameters
        )
        rows = [
            ("Metric", "Value"),
            ("Period days", report["period_days"]),
            ("Start date", report["start_date"]),
            ("End date", report["end_date"]),
            ("Department filter ID", report["filters"]["department_id"] or "All"),
            ("Team filter ID", report["filters"]["team_id"] or "All"),
            ("Employee filter ID", report["filters"]["employee_id"] or "All"),
            ("Project filter ID", report["filters"]["project_id"] or "All"),
            ("Task status filter", report["filters"]["task_status"] or "All"),
            ("Employees in scope", report["people_count"]),
            ("Tasks created", report["total_tasks"]),
            ("Approved in period", report["completed_task_count"]),
            ("Pending approvals", report["pending_approvals"]),
            ("Overdue tasks", report["overdue_task_count"]),
            ("On-time approvals", report["on_time_completion_count"]),
            ("On-time completion rate (%)", report["on_time_completion_rate"]),
            ("Review decisions", report["review_decision_count"]),
            ("Average review turnaround (hours)", report["average_review_turnaround_hours"]),
            ("Rework requests", report["rework_count"]),
            (),
            ("Date", "Tasks created", "Tasks approved"),
        ]
        approved_by_day = {item["date"]: item["count"] for item in report["daily_completed_task_counts"]}
        rows.extend(
            (item["date"], item["count"], approved_by_day.get(item["date"], 0))
            for item in report["daily_task_counts"]
        )
        response = HttpResponse(
            build_xlsx_report(rows),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="worksphere-task-report-{report["period_days"]}-days.xlsx"'
        response["Cache-Control"] = "private, no-store"
        return response


def build_pdf_report(report):
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, title="WorkSphere task report", pageCompression=0,
        leftMargin=42, rightMargin=42, topMargin=40, bottomMargin=40,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("WorkSphere team report", styles["Title"]),
        Paragraph(f"Report period: {report['start_date']} to {report['end_date']}", styles["Normal"]),
        Spacer(1, 16),
        Paragraph("Summary metrics", styles["Heading2"]),
    ]
    on_time_rate = report["on_time_completion_rate"]
    average_turnaround = report["average_review_turnaround_hours"]
    metrics = [
        ("Metric", "Value"),
        ("Employees in scope", report["people_count"]),
        ("Tasks created", report["total_tasks"]),
        ("Approved in period", report["completed_task_count"]),
        ("Pending approvals", report["pending_approvals"]),
        ("Overdue tasks", report["overdue_task_count"]),
        ("On-time approvals", report["on_time_completion_count"]),
        ("On-time completion rate (%)", "Not available" if on_time_rate is None else on_time_rate),
        ("Review decisions", report["review_decision_count"]),
        ("Average review turnaround (hours)", "Not available" if average_turnaround is None else average_turnaround),
        ("Rework requests", report["rework_count"]),
    ]
    metric_table = Table(metrics, colWidths=(310, 150), repeatRows=1, hAlign="LEFT")
    metric_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#153e35")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, colors.HexColor("#f1f5f3"))),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d5dfda")),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend((metric_table, Spacer(1, 18), Paragraph("Daily work trend", styles["Heading2"])))
    approved_by_day = {item["date"]: item["count"] for item in report["daily_completed_task_counts"]}
    trend_rows = [("Date", "Tasks created", "Tasks approved")]
    trend_rows.extend(
        (item["date"], item["count"], approved_by_day.get(item["date"], 0))
        for item in report["daily_task_counts"]
    )
    trend_table = Table(trend_rows, colWidths=(200, 130, 130), repeatRows=1, hAlign="LEFT")
    trend_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#153e35")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, colors.HexColor("#f1f5f3"))),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d5dfda")),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(trend_table)
    document.build(story)
    return output.getvalue()


class OrganizationAnalyticsPdfExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, organization_id):
        organization, membership = get_report_context(request, organization_id)
        if membership.role not in REPORT_ROLES:
            raise PermissionDenied("You do not have permission to export team reports.")
        parameters = get_report_parameters(request)
        report = organization_summary(
            organization=organization, membership=membership, user=request.user, **parameters
        )
        response = HttpResponse(build_pdf_report(report), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="worksphere-task-report-{report["period_days"]}-days.pdf"'
        response["Cache-Control"] = "private, no-store"
        return response
