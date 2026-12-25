from django.urls import path

from announcements.views import AnnouncementListCreateView


urlpatterns = [path("announcements/", AnnouncementListCreateView.as_view(), name="announcement-list")]
