"""Internal service-to-service URL configuration under ``/internal/v1/``."""

from django.urls import path

from apps.api.views.internal import InternalParseView

urlpatterns = [
    path("parse", InternalParseView.as_view(), name="internal-parse"),
]
