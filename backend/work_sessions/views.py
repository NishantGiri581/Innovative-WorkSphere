from rest_framework import generics, status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView
from organizations.models import Organization, OrganizationMembership
from people.models import Employee
from work_sessions.models import ActivityEvent, Device, WorkSession
from work_sessions.serializers import (
    ActivityEventBatchSerializer,
    ActivityEventReadSerializer,
    DeviceRegistrationSerializer,
    DeviceSerializer,
    WorkSessionSerializer,
    WorkSessionStartSerializer,
)
from work_sessions.services import register_device, save_activity_batch, start_work_session, stop_work_session

class DesktopOrganizationScopeMixin:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        try:
            self.membership = OrganizationMembership.objects.select_related("organization").get(
                organization_id=self.kwargs["organization_id"], user=request.user, is_active=True,
                organization__status=Organization.Status.ACTIVE)
        except OrganizationMembership.DoesNotExist:
            raise NotFound("Organization not found.") from None
        self.organization = self.membership.organization
        try:
            self.employee = Employee.objects.get(organization=self.organization, user=request.user, status=Employee.Status.ACTIVE)
        except Employee.DoesNotExist:
            raise NotFound("An active employee profile is required to use the desktop app.") from None
    def get_serializer_context(self):
        return {"request": self.request, "view": self, "organization": self.organization, "employee": self.employee}

class DeviceListCreateView(DesktopOrganizationScopeMixin, generics.ListCreateAPIView):
    serializer_class = DeviceSerializer
    def get_queryset(self):
        return Device.objects.filter(organization=self.organization, employee=self.employee)
    def create(self, request, *args, **kwargs):
        serializer = DeviceRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device, created = register_device(organization=self.organization, employee=self.employee, **serializer.validated_data)
        return Response(DeviceSerializer(device).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

class CurrentWorkSessionView(DesktopOrganizationScopeMixin, APIView):
    def get(self, request, organization_id):
        session = WorkSession.objects.filter(organization=self.organization, employee=self.employee, ended_at__isnull=True).first()
        return Response(WorkSessionSerializer(session).data if session else None)

class WorkSessionStartView(DesktopOrganizationScopeMixin, APIView):
    def post(self, request, organization_id):
        serializer = WorkSessionStartSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        session = start_work_session(organization=self.organization, employee=self.employee, device=serializer.validated_data["device_id"])
        return Response(WorkSessionSerializer(session).data, status=status.HTTP_201_CREATED)

class WorkSessionStopView(DesktopOrganizationScopeMixin, APIView):
    def post(self, request, organization_id, session_id):
        session = stop_work_session(organization=self.organization, employee=self.employee, session_id=session_id)
        return Response(WorkSessionSerializer(session).data)


class ActivityEventBatchView(DesktopOrganizationScopeMixin, APIView):
    def post(self, request, organization_id):
        serializer = ActivityEventBatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = save_activity_batch(
            organization=self.organization,
            employee=self.employee,
            device_id=serializer.validated_data["device_id"],
            session_id=serializer.validated_data["session_id"],
            events=serializer.validated_data["events"],
        )
        return Response(result, status=status.HTTP_200_OK)


class MyActivityEventListView(DesktopOrganizationScopeMixin, generics.ListAPIView):
    serializer_class = ActivityEventReadSerializer

    def get_queryset(self):
        return ActivityEvent.objects.filter(
            organization=self.organization, employee=self.employee
        ).order_by("-occurred_at", "id")
