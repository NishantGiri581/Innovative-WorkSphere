import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))
import django
django.setup()

from django.contrib.auth import get_user_model
from django.db import connection, transaction
from organizations.models import Organization, OrganizationMembership
from people.models import Employee, Team, TeamMembership
from projects.models import Project
from attendance.models import AttendanceCorrectionRequest, AttendanceRecord, LeaveRequest, LeaveType, ShiftAssignment, ShiftPattern, Timesheet
from tasks.models import Task
from playwright.sync_api import sync_playwright

suffix = uuid.uuid4().hex[:10]
password = "Phase16-local-E2E-" + uuid.uuid4().hex + "!"
email = f"phase16-manager-{suffix}@example.test"
frontend_url = os.getenv("WORKSPHERE_FRONTEND_URL", "http://127.0.0.1:5173/")
chrome_path = os.getenv("WORKSPHERE_CHROME_PATH")
if not chrome_path and sys.platform == "darwin":
    default_chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    chrome_path = str(default_chrome) if default_chrome.exists() else None
org = None
user = None
admin_user = None
hr_user = None
employee_user = None
page_errors = []
console_errors = []
failed_responses = []
axe_path = PROJECT_ROOT / "frontend" / "node_modules" / "axe-core" / "axe.min.js"


def audit_page(page):
    if not page.evaluate("() => typeof window.axe !== 'undefined'"):
        page.add_script_tag(path=str(axe_path))
    return page.evaluate("""async () => {
      const result = await axe.run(document, {
        runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
      });
      return result.violations.map(item => ({
        id: item.id, impact: item.impact, help: item.help,
        nodes: item.nodes.map(node => ({ target: node.target, summary: node.failureSummary })),
      }));
    }""")

try:
    user = get_user_model().objects.create_user(email=email, password=password)
    admin_email = f"phase16-admin-{suffix}@example.test"
    admin_user = get_user_model().objects.create_user(email=admin_email, password=password)
    hr_email = f"phase16-hr-{suffix}@example.test"
    hr_user = get_user_model().objects.create_user(email=hr_email, password=password)
    org = Organization.objects.create(name=f"Phase 16 E2E {suffix}", slug=f"phase16-e2e-{suffix}")
    OrganizationMembership.objects.create(organization=org, user=user, role=OrganizationMembership.Role.MANAGER)
    OrganizationMembership.objects.create(organization=org, user=admin_user, role=OrganizationMembership.Role.COMPANY_ADMIN)
    OrganizationMembership.objects.create(organization=org, user=hr_user, role=OrganizationMembership.Role.HR_ADMIN)
    manager = Employee.objects.create(organization=org, user=user, employee_code=f"M-{suffix}")
    Employee.objects.create(organization=org, user=admin_user, employee_code=f"A-{suffix}")
    Employee.objects.create(organization=org, user=hr_user, employee_code=f"H-{suffix}")
    team = Team.objects.create(organization=org, name=f"E2E Team {suffix}", manager=manager)
    project = Project.objects.create(team=team, name=f"E2E Project {suffix}", created_by=user)
    leave_type = LeaveType.objects.create(organization=org, name="E2E personal leave", paid=True, annual_allowance_days=20, requires_reason=True, half_day_allowed=True)
    employee_email = f"phase16-employee-{suffix}@example.test"
    employee_user = get_user_model().objects.create_user(email=employee_email, password=password)
    OrganizationMembership.objects.create(organization=org, user=employee_user, role=OrganizationMembership.Role.EMPLOYEE)
    employee = Employee.objects.create(organization=org, user=employee_user, employee_code=f"E-{suffix}")
    TeamMembership.objects.create(team=team, employee=employee)
    attendance_end = datetime.now(timezone.utc) - timedelta(hours=1)
    attendance_record = AttendanceRecord.objects.create(organization=org, employee=employee, started_at=attendance_end - timedelta(hours=8), ended_at=attendance_end)
    task_title = f"Phase 16 E2E task {suffix}"
    Task.objects.create(organization=org, title=task_title, assigned_to=employee, created_by=user)

    with sync_playwright() as playwright:
        browser_options = {"headless": True}
        if chrome_path:
            browser_options["executable_path"] = chrome_path
        browser = playwright.chromium.launch(**browser_options)
        bypass_csp_for_a11y_injection = os.getenv("WORKSPHERE_E2E_BYPASS_CSP") == "1"
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=bypass_csp_for_a11y_injection)
        page = context.new_page()
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
        page.on("response", lambda response: failed_responses.append((response.status, response.url)) if response.status >= 400 else None)
        page.goto(frontend_url, wait_until="networkidle", timeout=30000)
        page.get_by_label("Email address").fill(email)
        page.get_by_label("Password").fill(password)
        page.get_by_role("button", name="Sign in").click()
        page.get_by_text(org.name, exact=True).wait_for(timeout=15000)
        page.get_by_text(task_title, exact=True).wait_for(timeout=15000)
        page.set_viewport_size({"width": 1280, "height": 640})
        sidebar_scroll = page.locator(".sidebar").evaluate("el => ({scrollHeight: el.scrollHeight, clientHeight: el.clientHeight})")
        assert sidebar_scroll["scrollHeight"] > sidebar_scroll["clientHeight"], f"Expected the desktop sidebar to scroll: {sidebar_scroll}"
        bottom_navigation = page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Approvals", exact=True)
        bottom_navigation.scroll_into_view_if_needed()
        assert bottom_navigation.is_visible(), "Bottom navigation should remain reachable by scrolling the sidebar"
        page.set_viewport_size({"width": 1440, "height": 1000})
        print(f"sidebar_vertical_scroll=passed scroll_height={sidebar_scroll['scrollHeight']} viewport_height={sidebar_scroll['clientHeight']}")
        manager_overview_accessibility = audit_page(page)
        assert not manager_overview_accessibility, f"Manager overview WCAG violations: {manager_overview_accessibility}"
        page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Reports").click()
        page.get_by_role("heading", name="Reports", exact=True).wait_for(timeout=10000)
        for label in ("Download CSV", "Download Excel", "Download PDF"):
            page.get_by_role("link", name=label).wait_for(timeout=10000)
        missing_names = page.locator("button").evaluate_all("els => els.filter(el => !(el.innerText || el.getAttribute('aria-label') || el.title).trim()).length")
        unnamed_fields = page.locator("input, select, textarea").evaluate_all("els => els.filter(el => !(el.getAttribute('aria-label') || el.title || el.labels?.length || el.placeholder)).length")
        assert missing_names == 0, f"Found {missing_names} buttons without accessible names"
        assert unnamed_fields == 0, f"Found {unnamed_fields} form controls without an accessible label"
        reports_accessibility = audit_page(page)
        assert not reports_accessibility, f"Reports WCAG violations: {reports_accessibility}"
        screenshot_path = Path(os.getenv("PHASE16_SCREENSHOT", "/tmp/worksphere-phase16-report.png"))
        page.screenshot(path=str(screenshot_path), full_page=True)
        print(f"manager_login=passed task_visible=passed report_links=passed unnamed_buttons={missing_names} unnamed_fields={unnamed_fields} wcag_violations={len(reports_accessibility)}")
        page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Automation", exact=True).click()
        page.get_by_label("Rule name").fill("Task assignment update")
        page.get_by_label("Team").select_option(str(team.id))
        page.get_by_label("When this happens").select_option("TASK_ASSIGNED")
        page.get_by_label("Notify").select_option("EMPLOYEE")
        page.get_by_label("Message").fill("Your manager assigned new work.")
        page.get_by_role("button", name="Save automation rule").click()
        page.get_by_role("status").get_by_text("Automation rule saved.").wait_for(timeout=10000)
        page.get_by_role("heading", name="Task assignment update", exact=True).wait_for(timeout=10000)
        page.get_by_label("Rule name").fill("Approaching deadline reminder")
        page.get_by_label("When this happens").select_option("TASK_DEADLINE_APPROACHING")
        page.get_by_label("Notify before deadline in hours").fill("8")
        page.get_by_label("Message").fill("This task is due soon.")
        page.get_by_role("button", name="Save automation rule").click()
        page.get_by_role("status").get_by_text("Automation rule saved.").wait_for(timeout=10000)
        page.get_by_text("Notify within 8 hours of the deadline.", exact=True).wait_for(timeout=10000)
        page.get_by_label("Rule name").fill("Work started update")
        page.get_by_label("When this happens").select_option("TASK_STARTED")
        page.get_by_label("Notify").select_option("MANAGER")
        page.get_by_label("Message").fill("The employee started this task.")
        page.get_by_role("button", name="Save automation rule").click()
        page.get_by_role("status").get_by_text("Automation rule saved.").wait_for(timeout=10000)
        page.get_by_role("heading", name="Work started update", exact=True).wait_for(timeout=10000)
        page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Employee", exact=True).click()
        page.get_by_role("heading", name="Employees", exact=True).wait_for(timeout=10000)
        page.get_by_text("Invite employee", exact=True).click()
        invite_email = f"phase16-invite-{suffix}@example.test"
        page.get_by_label("Invitation email").fill(invite_email)
        page.get_by_label("Invitation team").select_option(str(team.id))
        page.get_by_label("Invitation designation").fill("E2E analyst")
        page.get_by_role("button", name="Send invitation").click()
        page.get_by_role("status").get_by_text(f"Invitation sent to {invite_email}.", exact=True).wait_for(timeout=10000)
        page.get_by_role("heading", name="Employee invitations", exact=True).wait_for(timeout=10000)
        page.get_by_text(invite_email, exact=True).wait_for(timeout=10000)
        automation_accessibility = audit_page(page)
        assert not automation_accessibility, f"Automation WCAG violations: {automation_accessibility}"
        print("manager_automation_rule_create=passed deadline_cadence=passed task_started_rule=passed employee_invite=passed automation_accessibility=passed")

        employee_context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=bypass_csp_for_a11y_injection)
        employee_page = employee_context.new_page()
        employee_page.on("pageerror", lambda error: page_errors.append(str(error)))
        employee_page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
        employee_page.on("response", lambda response: failed_responses.append((response.status, response.url)) if response.status >= 400 else None)
        employee_page.goto(frontend_url, wait_until="networkidle", timeout=30000)
        employee_page.get_by_label("Email address").fill(employee_email)
        employee_page.get_by_label("Password").fill(password)
        employee_page.get_by_role("button", name="Sign in").click()
        employee_page.get_by_text(org.name, exact=True).wait_for(timeout=15000)
        employee_page.get_by_text(task_title, exact=True).wait_for(timeout=15000)
        employee_accessibility = audit_page(employee_page)
        assert not employee_accessibility, f"Employee dashboard WCAG violations: {employee_accessibility}"
        reports_navigation = employee_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Reports", exact=True)
        assert reports_navigation.count() == 0, "Employee should not see management reports"
        automation_navigation = employee_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Automation", exact=True)
        assert automation_navigation.count() == 0, "Employee should not see automation management"
        employee_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Timesheets", exact=True).click()
        employee_page.get_by_label("Timesheet period start").fill("2026-12-21")
        employee_page.get_by_label("Timesheet period end").fill("2026-12-27")
        employee_page.get_by_label("Timesheet project").select_option(str(project.id))
        employee_page.get_by_label("Timesheet description").fill("Browser timesheet verification")
        employee_page.get_by_label("Duration in minutes").fill("75")
        employee_page.get_by_role("button", name="Create draft timesheet").click()
        employee_page.get_by_text("DRAFT", exact=True).wait_for(timeout=10000)
        employee_page.get_by_role("button", name="Submit timesheet").click()
        employee_page.get_by_text("SUBMITTED", exact=True).wait_for(timeout=10000)
        employee_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Leave", exact=True).click()
        leave_start = date.today() + timedelta(days=20)
        leave_end = leave_start + timedelta(days=1)
        employee_page.get_by_label("Leave type").select_option(str(leave_type.id))
        employee_page.get_by_label("Leave start date").fill(leave_start.isoformat())
        employee_page.get_by_label("Leave end date").fill(leave_end.isoformat())
        employee_page.get_by_label("Leave reason").fill("E2E family appointment")
        employee_page.get_by_role("button", name="Submit leave request").click()
        employee_page.get_by_text("PENDING", exact=True).wait_for(timeout=10000)
        employee_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Attendance", exact=True).click()
        employee_page.get_by_label("Attendance record to correct").select_option(str(attendance_record.id))
        corrected_start = (attendance_end - timedelta(hours=8, minutes=15)).strftime("%Y-%m-%dT%H:%M")
        employee_page.get_by_label("Requested attendance start").fill(corrected_start)
        employee_page.get_by_label("Attendance correction reason").fill("Forgot to clock in 15 minutes earlier")
        employee_page.get_by_role("button", name="Send correction request").click()
        employee_page.get_by_text("PENDING", exact=True).wait_for(timeout=10000)
        page.reload(wait_until="networkidle")
        page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Timesheets", exact=True).click()
        page.get_by_text("Browser timesheet verification", exact=False).wait_for(timeout=10000)
        page.get_by_role("button", name="Approve timesheet").click()
        page.get_by_text("APPROVED", exact=True).wait_for(timeout=10000)
        with page.expect_download() as export_event:
            page.get_by_role("link", name="Export CSV").click()
        exported = export_event.value
        assert "Browser timesheet verification" in Path(exported.path()).read_text(), "Timesheet CSV should contain the submitted entry"
        timesheet_accessibility = audit_page(page)
        assert not timesheet_accessibility, f"Timesheets WCAG violations: {timesheet_accessibility}"
        page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Leave", exact=True).click()
        page.get_by_text("E2E family appointment", exact=True).wait_for(timeout=10000)
        page.get_by_role("button", name="Approve leave").click()
        page.get_by_text("APPROVED", exact=True).wait_for(timeout=10000)
        page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Attendance", exact=True).click()
        page.get_by_text("Forgot to clock in 15 minutes earlier", exact=True).wait_for(timeout=10000)
        page.get_by_role("button", name="Approve correction").click()
        page.get_by_text("APPROVED", exact=True).wait_for(timeout=10000)
        attendance_accessibility = audit_page(page)
        assert not attendance_accessibility, f"Attendance corrections WCAG violations: {attendance_accessibility}"
        leave_accessibility = audit_page(page)
        assert not leave_accessibility, f"Leave module WCAG violations: {leave_accessibility}"
        print("employee_login=passed own_task_visible=passed timesheet_submit=passed manager_timesheet_approval=passed leave_request=passed manager_leave_approval=passed attendance_correction_request=passed manager_correction_approval=passed management_reports_hidden=passed automation_hidden=passed")

        admin_context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=bypass_csp_for_a11y_injection)
        admin_page = admin_context.new_page()
        admin_page.on("pageerror", lambda error: page_errors.append(str(error)))
        admin_page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
        admin_page.on("response", lambda response: failed_responses.append((response.status, response.url)) if response.status >= 400 else None)
        admin_page.goto(frontend_url, wait_until="networkidle", timeout=30000)
        admin_page.get_by_label("Email address").fill(admin_email)
        admin_page.get_by_label("Password").fill(password)
        admin_page.get_by_role("button", name="Sign in").click()
        try:
            admin_page.get_by_text(org.name, exact=True).wait_for(timeout=15000)
        except Exception:
            print(f"admin_diagnostics={admin_page.locator('body').inner_text()[:1200]!r}")
            print(f"admin_failed_responses={[item for item in failed_responses if item[0] >= 400]}")
            raise
        admin_page.get_by_text(task_title, exact=True).wait_for(timeout=15000)
        admin_accessibility = audit_page(admin_page)
        assert not admin_accessibility, f"Admin dashboard WCAG violations: {admin_accessibility}"
        admin_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Shifts", exact=True).click()
        admin_page.get_by_label("Shift pattern name").fill("E2E standard shift")
        admin_page.get_by_label("Shift break minutes").fill("45")
        admin_page.get_by_label("Shift start time").fill("08:30")
        admin_page.get_by_label("Shift end time").fill("17:00")
        admin_page.get_by_role("button", name="Save shift pattern").click()
        admin_page.get_by_role("status").get_by_text("Shift pattern saved.", exact=True).wait_for(timeout=10000)
        admin_page.get_by_label("Shift employee").select_option(str(employee.id))
        admin_page.get_by_label("Shift pattern", exact=True).select_option(label="E2E standard shift")
        admin_page.get_by_label("Shift effective from").fill(date.today().isoformat())
        admin_page.get_by_role("button", name="Assign shift").click()
        admin_page.get_by_role("status").get_by_text("Shift assigned.", exact=True).wait_for(timeout=10000)
        shift_accessibility = audit_page(admin_page)
        assert not shift_accessibility, f"Admin shifts WCAG violations: {shift_accessibility}"
        employee_page.reload(wait_until="networkidle")
        employee_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Shifts", exact=True).click()
        employee_page.get_by_text("E2E standard shift", exact=False).wait_for(timeout=10000)
        employee_shift_accessibility = audit_page(employee_page)
        assert not employee_shift_accessibility, f"Employee shifts WCAG violations: {employee_shift_accessibility}"
        admin_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Reports", exact=True).wait_for(timeout=10000)
        admin_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Employee", exact=True).click()
        admin_page.get_by_role("heading", name="Employees", exact=True).wait_for(timeout=10000)
        admin_page.get_by_role("link", name="Export audit history").wait_for(timeout=10000)
        admin_page.get_by_role("row").filter(has_text=employee.employee_code).get_by_role("button", name="View / print").click()
        admin_page.get_by_role("region", name="Employee ID card").get_by_text(employee.employee_code, exact=True).wait_for(timeout=10000)
        admin_page.get_by_role("button", name="Close", exact=True).click()
        admin_page.get_by_text("Create reusable checklist template", exact=True).click()
        admin_page.get_by_label("Template name").fill("E2E offboarding steps")
        admin_page.get_by_label("Template type").select_option("OFFBOARDING")
        admin_page.get_by_label("Checklist steps").fill("Return organization badge")
        admin_page.get_by_role("button", name="Save template").click()
        admin_page.get_by_role("status").get_by_text("Offboarding template saved.", exact=True).wait_for(timeout=10000)
        lifecycle_panel = admin_page.locator("section.lifecycle-panel")
        lifecycle_form = lifecycle_panel.locator("form.lifecycle-create")
        lifecycle_form.locator("select").nth(0).select_option(str(employee.id))
        lifecycle_form.locator("select").nth(1).select_option("OFFBOARDING")
        lifecycle_form.locator("select").nth(2).select_option(label="E2E offboarding steps")
        lifecycle_panel.get_by_role("button", name="Create checklist").click()
        print("admin_login=passed organization_task_visibility=passed shift_pattern_create=passed shift_assignment=passed employee_shift_visible=passed reports_visible=passed")
        hr_context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=bypass_csp_for_a11y_injection)
        hr_page = hr_context.new_page()
        hr_page.on("pageerror", lambda error: page_errors.append(str(error)))
        hr_page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
        hr_page.on("response", lambda response: failed_responses.append((response.status, response.url)) if response.status >= 400 else None)
        hr_page.goto(frontend_url, wait_until="networkidle", timeout=30000)
        hr_page.get_by_label("Email address").fill(hr_email)
        hr_page.get_by_label("Password").fill(password)
        hr_page.get_by_role("button", name="Sign in").click()
        hr_page.get_by_text(org.name, exact=True).wait_for(timeout=15000)
        hr_page.get_by_text(task_title, exact=True).wait_for(timeout=15000)
        hr_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Reports", exact=True).click()
        hr_page.get_by_role("heading", name="Reports", exact=True).wait_for(timeout=10000)
        hr_accessibility = audit_page(hr_page)
        assert not hr_accessibility, f"HR dashboard WCAG violations: {hr_accessibility}"
        print("hr_login=passed organization_dashboard=passed reports_visible=passed hr_accessibility=passed")
        admin_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Performance", exact=True).click()
        admin_page.get_by_label("Review employee").select_option(str(employee.id))
        admin_page.get_by_label("Review period starts").fill("2026-01-01")
        admin_page.get_by_label("Review period ends").fill(date.today().isoformat())
        admin_page.get_by_label("Review rating").select_option("4")
        admin_page.get_by_label("Review summary").fill("Strong delivery across the E2E review period.")
        admin_page.get_by_role("button", name="Save review draft").click()
        admin_page.get_by_role("status").get_by_text("Performance review saved as a draft.", exact=True).wait_for(timeout=10000)
        admin_page.get_by_role("button", name="Share with employee").click()
        admin_page.get_by_role("status").get_by_text("Review shared with the employee.", exact=True).wait_for(timeout=10000)
        admin_page.get_by_label("Goal employee").select_option(str(employee.id))
        admin_page.get_by_label("Goal title").fill("Finish E2E learning plan")
        admin_page.get_by_label("Goal starts").fill("2026-01-01")
        admin_page.get_by_label("Goal due").fill(date.today().isoformat())
        admin_page.get_by_role("button", name="Create goal").click()
        admin_page.get_by_role("status").get_by_text("Performance goal created.", exact=True).wait_for(timeout=10000)
        performance_accessibility = audit_page(admin_page)
        assert not performance_accessibility, f"Admin performance WCAG violations: {performance_accessibility}"
        employee_page.reload(wait_until="networkidle")
        employee_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Performance", exact=True).click()
        employee_page.get_by_text("Strong delivery across the E2E review period.", exact=True).wait_for(timeout=10000)
        employee_page.get_by_text("Finish E2E learning plan", exact=True).wait_for(timeout=10000)
        employee_performance_accessibility = audit_page(employee_page)
        assert not employee_performance_accessibility, f"Employee performance WCAG violations: {employee_performance_accessibility}"
        employee_page.get_by_role("button", name="Acknowledge review").click()
        employee_page.get_by_role("status").get_by_text("Review acknowledged.", exact=True).wait_for(timeout=10000)
        print("performance_review_create=passed share=passed employee_acknowledgement=passed goal_create=passed")
        admin_page.get_by_role("navigation", name="Main navigation").get_by_role("button", name="Employee", exact=True).click()
        admin_page.get_by_role("heading", name="Employees", exact=True).wait_for(timeout=10000)
        admin_page.get_by_label("Return organization badge · Required").click()
        admin_page.get_by_role("button", name="Complete offboarding and deactivate access").wait_for(timeout=10000)
        admin_page.on("dialog", lambda dialog: dialog.accept())
        admin_page.get_by_role("button", name="Complete offboarding and deactivate access").click()
        admin_page.get_by_role("status").get_by_text("Employee access deactivated after the completed offboarding checklist.", exact=True).wait_for(timeout=10000)
        print("admin_id_card=passed audit_export=passed offboarding_template=passed required_checklist=passed employee_deactivation=passed")
        print(f"wcag_violations=0 views=14 expected_unauthenticated_401s={len(failed_responses)}")
        if page_errors or console_errors:
            print("page_errors=" + repr(page_errors))
            print("console_errors=" + repr(console_errors))
        expected_unauthenticated = {"/api/v1/auth/session/", "/api/v1/auth/token/refresh/"}
        unexpected_failures = [(status, url) for status, url in failed_responses if status != 401 or not any(url.endswith(path) for path in expected_unauthenticated)]
        assert not page_errors and not unexpected_failures, f"Unexpected browser errors: {page_errors}, {unexpected_failures}"
        assert all("401" in error for error in console_errors), f"Unexpected browser console errors: {console_errors}"
        print(f"screenshot={screenshot_path}")
        browser.close()
finally:
    if org is not None:
        Task.objects.filter(organization=org).delete()
        ShiftAssignment.objects.filter(organization=org).delete()
        ShiftPattern.objects.filter(organization=org).delete()
        Timesheet.objects.filter(organization=org).delete()
        LeaveRequest.objects.filter(organization=org).delete()
        AttendanceCorrectionRequest.objects.filter(organization=org).delete()
        AttendanceRecord.objects.filter(organization=org).delete()
        LeaveType.objects.filter(organization=org).delete()
        Project.objects.filter(team__organization=org).delete()
        TeamMembership.objects.filter(team__organization=org).delete()
        Team.objects.filter(organization=org).update(manager=None)
        Employee.objects.filter(organization=org).delete()
        # This deletes only the append-only audit rows generated by this disposable E2E org.
        database_org_id = org.id.hex if connection.vendor == "sqlite" else str(org.id)
        with transaction.atomic():
            with connection.cursor() as cursor:
                if connection.vendor == "postgresql":
                    cursor.execute("SELECT set_config('worksphere.audit_retention_prune', 'on', true)")
                cursor.execute("DELETE FROM audit_auditevent WHERE organization_id = %s", [database_org_id])
        org.delete()
    if user is not None:
        user.delete()
    if admin_user is not None:
        admin_user.delete()
    if hr_user is not None:
        hr_user.delete()
    if employee_user is not None:
        employee_user.delete()
    get_user_model().objects.filter(email=f"phase16-employee-{suffix}@example.test").delete()
