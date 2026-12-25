from django.urls import path

from helpdesk.views import HelpdeskSlaPolicyView, HelpdeskTicketAttachmentDownloadView, HelpdeskTicketAttachmentListCreateView, HelpdeskTicketDetailView, HelpdeskTicketListCreateView, HelpdeskTicketMessageListCreateView


urlpatterns = [
    path("helpdesk/sla/", HelpdeskSlaPolicyView.as_view(), name="helpdesk-sla-policy"),
    path("helpdesk/tickets/", HelpdeskTicketListCreateView.as_view(), name="helpdesk-ticket-list"),
    path("helpdesk/tickets/<uuid:ticket_id>/", HelpdeskTicketDetailView.as_view(), name="helpdesk-ticket-detail"),
    path("helpdesk/tickets/<uuid:ticket_id>/messages/", HelpdeskTicketMessageListCreateView.as_view(), name="helpdesk-ticket-messages"),
    path("helpdesk/tickets/<uuid:ticket_id>/attachments/", HelpdeskTicketAttachmentListCreateView.as_view(), name="helpdesk-ticket-attachments"),
    path("helpdesk/tickets/<uuid:ticket_id>/attachments/<uuid:attachment_id>/download/", HelpdeskTicketAttachmentDownloadView.as_view(), name="helpdesk-ticket-attachment-download"),
]
