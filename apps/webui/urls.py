"""Browser-facing wiki routes."""

from django.urls import path

from apps.webui.views.pages import page_view

urlpatterns = [
    path("<path:title>", page_view, name="wiki-page"),
]
