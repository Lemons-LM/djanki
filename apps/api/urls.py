"""API v1 URL configuration."""

from django.urls import path

from apps.api.views import (
    CategoryBindingsView,
    CategoryMembersView,
    IpBlocksView,
    LiftBlockView,
    NamespacesView,
    PageDetailView,
    PageEditView,
    PageListCreateView,
    PageMoveView,
    PageProtectView,
    PageRestoreView,
    PageRevisionsView,
    PlaceBlockView,
    RecentChangesView,
    RevisionDetailView,
    RevisionDiffView,
    RevisionSlotsView,
    TitleBindingsView,
    TitleResolveView,
    UserBlockView,
    UserBlocksView,
    UserUnblockView,
)

urlpatterns = [
    path("blocks/", PlaceBlockView.as_view(), name="api-block-place"),
    path("blocks/lift", LiftBlockView.as_view(), name="api-block-lift"),
    path("blocks/ip/", IpBlocksView.as_view(), name="api-block-ip"),
    path("categories/members/", CategoryMembersView.as_view(), name="api-category-members"),
    path("categories/bindings/", CategoryBindingsView.as_view(), name="api-category-bindings"),
    path("pages/", PageListCreateView.as_view(), name="api-page-list"),
    path("recent-changes/", RecentChangesView.as_view(), name="api-recent-changes"),
    path("pages/<int:page_id>/", PageDetailView.as_view(), name="api-page-detail"),
    path("pages/<int:page_id>/edit", PageEditView.as_view(), name="api-page-edit"),
    path(
        "pages/<int:page_id>/revisions/",
        PageRevisionsView.as_view(),
        name="api-page-revisions",
    ),
    path(
        "pages/<int:page_id>/restore",
        PageRestoreView.as_view(),
        name="api-page-restore",
    ),
    path("pages/<int:page_id>/move", PageMoveView.as_view(), name="api-page-move"),
    path(
        "pages/<int:page_id>/protect",
        PageProtectView.as_view(),
        name="api-page-protect",
    ),
    path(
        "revisions/<str:lookup>/",
        RevisionDetailView.as_view(),
        name="api-revision-detail",
    ),
    path(
        "revisions/<str:lookup>/diff/",
        RevisionDiffView.as_view(),
        name="api-revision-diff",
    ),
    path(
        "revisions/<str:lookup>/slots/",
        RevisionSlotsView.as_view(),
        name="api-revision-slots",
    ),
    path("namespaces/", NamespacesView.as_view(), name="api-namespaces"),
    path("titles/bindings/", TitleBindingsView.as_view(), name="api-title-bindings"),
    path("titles/", TitleResolveView.as_view(), name="api-title-resolve"),
    path(
        "users/<int:user_id>/block",
        UserBlockView.as_view(),
        name="api-user-block",
    ),
    path(
        "users/<int:user_id>/unblock",
        UserUnblockView.as_view(),
        name="api-user-unblock",
    ),
    path(
        "users/<int:user_id>/blocks/",
        UserBlocksView.as_view(),
        name="api-user-blocks",
    ),
]
