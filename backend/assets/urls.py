from django.urls import path

from assets.views import AssetDetailView, AssetListCreateView


urlpatterns = [
    path("assets/", AssetListCreateView.as_view(), name="asset-list"),
    path("assets/<uuid:pk>/", AssetDetailView.as_view(), name="asset-detail"),
]
