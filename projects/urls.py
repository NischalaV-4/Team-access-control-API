from django.urls import path
from .views import (
    ProjectListCreateAPIView,
    ProjectDetailAPIView,
)
urlpatterns = [
    path("organizations/<uuid:organization_id>/projects/",ProjectListCreateAPIView.as_view(),name="project-list-create"),
    path("organizations/<uuid:organization_id>/projects/<uuid:pk>/",ProjectDetailAPIView.as_view(),name="project-detail"),
]