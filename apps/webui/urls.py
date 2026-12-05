"""Browser-facing wiki routes."""

from django.urls import path

from apps.webui.views.accounts import login_view, logout_view, register_view
from apps.webui.views.navigation import (
    history_view,
    home_view,
    recent_changes_view,
    revision_view,
    search_view,
    watchlist_view,
)
from apps.webui.views.pages import edit_view, page_view, watch_view, upload_view
from apps.webui.views.paragraphs import (
    paragraph_edit_view,
    paragraph_lock_view,
    paragraphs_view,
    proposal_apply_view,
    proposal_decide_view,
    proposal_withdraw_view,
)
from apps.webui.views.special import (
    special_action_view,
    special_category_tree_view,
    special_index_view,
    special_listing_view,
    special_maintenance_view,
    special_namespaces_view,
    special_page_info_view,
    special_random_view,
    special_statistics_view,
    special_version_view,
)

urlpatterns = [
    path("", home_view, name="wiki-home"),
    path("login/", login_view, name="wiki-login"),
    path("logout/", logout_view, name="wiki-logout"),
    path("register/", register_view, name="wiki-register"),
    path("recent-changes/", recent_changes_view, name="wiki-recent-changes"),
    path("watchlist/", watchlist_view, name="wiki-watchlist"),
    path("upload/", upload_view, name="wiki-upload"),
    path("search/", search_view, name="wiki-search"),
    path("special/", special_index_view, name="wiki-special-index"),
    path(
        "special/maintenance/",
        special_maintenance_view,
        name="wiki-special-maintenance",
    ),
    path(
        "special/maintenance/<slug:action>/",
        special_action_view,
        name="wiki-special-action",
    ),
    path("special/random/", special_random_view, name="wiki-special-random"),
    path("special/page-info/", special_page_info_view, name="wiki-special-page-info"),
    path(
        "special/category-tree/",
        special_category_tree_view,
        name="wiki-special-category-tree",
    ),
    path("special/statistics/", special_statistics_view, name="wiki-special-statistics"),
    path("special/version/", special_version_view, name="wiki-special-version"),
    path(
        "special/namespaces/",
        special_namespaces_view,
        name="wiki-special-namespaces",
    ),
    path("special/<slug:listing>/", special_listing_view, name="wiki-special-listing"),
    path("r/<str:lookup>", revision_view, name="wiki-revision"),
    path(
        "paragraphs/<path:title>/proposals/<int:proposal_id>/decide",
        proposal_decide_view,
        name="wiki-paragraph-proposal-decide",
    ),
    path(
        "paragraphs/<path:title>/proposals/<int:proposal_id>/apply",
        proposal_apply_view,
        name="wiki-paragraph-proposal-apply",
    ),
    path(
        "paragraphs/<path:title>/proposals/<int:proposal_id>/withdraw",
        proposal_withdraw_view,
        name="wiki-paragraph-proposal-withdraw",
    ),
    path("paragraphs/<path:title>/lock", paragraph_lock_view, name="wiki-paragraph-lock"),
    path("paragraphs/<path:title>/edit", paragraph_edit_view, name="wiki-paragraph-edit"),
    path("paragraphs/<path:title>", paragraphs_view, name="wiki-paragraphs"),
    path("edit/<path:title>", edit_view, name="wiki-edit"),
    path("history/<path:title>", history_view, name="wiki-history"),
    path("watch/<path:title>", watch_view, name="wiki-watch"),
    path("wiki/<path:title>", page_view, name="wiki-page"),
]
