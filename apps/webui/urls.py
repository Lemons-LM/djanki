"""Browser-facing wiki routes."""

from django.urls import path

from apps.webui.views.pages import edit_view, page_view

urlpatterns = [
    path("<path:title>/edit", edit_view, name="wiki-edit"),
    path("<path:title>", page_view, name="wiki-page"),
]
