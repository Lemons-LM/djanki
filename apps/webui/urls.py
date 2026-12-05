"""Browser-facing wiki routes."""

from django.urls import path

from apps.webui.views.navigation import (
    home_view,
    recent_changes_view,
    revision_view,
    search_view,
    watchlist_view,
)
from apps.webui.views.pages import page_view, upload_view

urlpatterns = [
    path("", home_view, name="wiki-home"),
    path("recent-changes/", recent_changes_view, name="wiki-recent-changes"),
    path("watchlist/", watchlist_view, name="wiki-watchlist"),
    path("upload/", upload_view, name="wiki-upload"),
    path("search/", search_view, name="wiki-search"),
    path("r/<str:lookup>", revision_view, name="wiki-revision"),
    path("wiki/<path:title>", page_view, name="wiki-page"),
]
