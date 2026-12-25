from django.urls import path

from attendance.shift_views import ShiftAssignmentListCreateView, ShiftPatternDetailView, ShiftPatternListCreateView
from attendance.correction_views import AttendanceCorrectionActionView, AttendanceCorrectionListCreateView
from attendance.leave_views import LeaveBalanceListView, LeaveRequestActionView, LeaveRequestListCreateView, LeaveTypeDetailView, LeaveTypeListCreateView, OrganizationHolidayDetailView, OrganizationHolidayListCreateView
from attendance.views import AttendanceClockInView, AttendanceClockOutView, AttendanceListView, AttendanceMonthlySummaryView, TimesheetDetailView, TimesheetListCreateView, TimesheetTransitionView, TimesheetExportView

urlpatterns = [
    path("attendance/", AttendanceListView.as_view(), name="attendance-list"),
    path("attendance/monthly-summary/", AttendanceMonthlySummaryView.as_view(), name="attendance-monthly-summary"),
    path("attendance/clock-in/", AttendanceClockInView.as_view(), name="attendance-clock-in"),
    path("attendance/clock-out/", AttendanceClockOutView.as_view(), name="attendance-clock-out"),
    path("timesheets/", TimesheetListCreateView.as_view(), name="timesheet-list-create"),
    path("timesheets/export.csv", TimesheetExportView.as_view(), name="timesheet-export-csv"),
    path("timesheets/<uuid:timesheet_id>/", TimesheetDetailView.as_view(), name="timesheet-detail"),
    path("timesheets/<uuid:timesheet_id>/<str:action>/", TimesheetTransitionView.as_view(), name="timesheet-transition"),
    path("shift-patterns/", ShiftPatternListCreateView.as_view(), name="shift-pattern-list-create"),
    path("shift-patterns/<uuid:shift_pattern_id>/", ShiftPatternDetailView.as_view(), name="shift-pattern-detail"),
    path("shift-assignments/", ShiftAssignmentListCreateView.as_view(), name="shift-assignment-list-create"),
    path("attendance-corrections/", AttendanceCorrectionListCreateView.as_view(), name="attendance-correction-list-create"),
    path("attendance-corrections/<uuid:correction_id>/<str:action>/", AttendanceCorrectionActionView.as_view(), name="attendance-correction-action"),
    path("leave-types/", LeaveTypeListCreateView.as_view(), name="leave-type-list-create"),
    path("leave-types/<uuid:leave_type_id>/", LeaveTypeDetailView.as_view(), name="leave-type-detail"),
    path("holidays/", OrganizationHolidayListCreateView.as_view(), name="organization-holiday-list-create"),
    path("holidays/<uuid:holiday_id>/", OrganizationHolidayDetailView.as_view(), name="organization-holiday-detail"),
    path("leave-requests/", LeaveRequestListCreateView.as_view(), name="leave-request-list-create"),
    path("leave-requests/<uuid:leave_request_id>/<str:action>/", LeaveRequestActionView.as_view(), name="leave-request-action"),
    path("leave-balances/", LeaveBalanceListView.as_view(), name="leave-balance-list"),
]
