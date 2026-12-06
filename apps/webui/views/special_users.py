"""Special pages for user rights and block management."""

from __future__ import annotations

import ipaddress

from django.contrib import messages
from django.contrib.auth.models import Group
from django.db.models import Count
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext
from apps.interface.services.messages import ui as _

from apps.core.permissions import can
from apps.user.exceptions import InvalidBlock, InvalidUserRights
from apps.user.models import Block, GroupGrant, WikiUser
from apps.user.services.blocks import block_ip, block_user, unblock_ip, unblock_user
from apps.user.services.rights import (
    GROUP_METADATA,
    assignable_group_options,
    change_user_groups,
    user_rights_state,
)
from apps.webui.forms import BlockForm, UnblockForm, UserRightsForm


def _forbidden(message: str) -> HttpResponse:
    """Return a short permission-denied response."""
    return HttpResponseForbidden(message)


def user_rights_view(request: HttpRequest) -> HttpResponse:
    """Load an account, show its groups and save the checked set."""
    if not can(request.user, "change_user_rights"):
        return _forbidden(_("You may not change user rights."))

    username = request.POST.get("user") or request.GET.get("user") or ""
    target = (
        WikiUser.objects.filter(username__iexact=username, is_deleted=False).first()
        if username
        else None
    )
    allowed = {option["name"] for option in assignable_group_options(request.user)}
    current: set[str] = set()
    selected: set[str] = set()
    if target is not None:
        current = set(target.groups.filter(name__in=allowed).values_list("name", flat=True))
        selected = current

    if request.method == "POST":
        form = UserRightsForm(request.POST, actor=request.user)
        if target is None:
            form.add_error("user", _("No such account."))
        elif form.is_valid():
            selected = set(form.cleaned_data["groups"])
            add = selected - current
            remove = current - selected
            try:
                change_user_groups(
                    target=target,
                    actor=request.user,
                    add=add,
                    remove=remove,
                    reason=form.cleaned_data["reason"],
                    expires_at=form.cleaned_data["expires"],
                )
            except InvalidUserRights as exc:
                form.add_error(None, exc.message)
            else:
                messages.success(request, _("The user rights were changed."))
                return redirect(f"{reverse('wiki-special-user-rights')}?user={target.username}")
        else:
            selected = set(request.POST.getlist("groups"))
    else:
        form = UserRightsForm(
            initial=(
                {"user": target.username, "groups": sorted(selected)} if target is not None else {}
            ),
            actor=request.user,
        )

    group_options = [
        {**option, "selected": option["name"] in selected}
        for option in assignable_group_options(request.user)
    ]
    state = user_rights_state(target) if target is not None else None
    grant_query = (
        GroupGrant.objects.filter(user=target)
        .select_related("group", "granted_by", "revoked_by")
        .order_by("-granted_at", "-id")[:50]
        if target is not None
        else []
    )
    grants = [
        {
            "grant": grant,
            "group_label": (
                gettext(GROUP_METADATA[grant.group.name].label)
                if grant.group.name in GROUP_METADATA
                else grant.group.name
            ),
        }
        for grant in grant_query
    ]
    return render(
        request,
        "webui/special/user_rights.html",
        {
            "form": form,
            "target": target,
            "username": username,
            "state": state,
            "grants": grants,
            "group_options": group_options,
        },
    )


def group_rights_view(request: HttpRequest) -> HttpResponse:
    """Render the group-by-permission matrix."""
    if not can(request.user, "read"):
        return _forbidden(_("You may not read this wiki."))

    groups = list(
        Group.objects.prefetch_related("permissions")
        .annotate(member_count=Count("user"))
        .order_by("name")
    )
    rows = []
    for group in groups:
        metadata = GROUP_METADATA.get(group.name)
        rows.append(
            {
                "name": group.name,
                "label": gettext(metadata.label) if metadata else group.name,
                "description": gettext(metadata.description) if metadata else "",
                "implicit": metadata.implicit if metadata else False,
                "members": group.member_count,
                "permissions": sorted(
                    f"{permission.content_type.app_label}.{permission.codename}"
                    for permission in group.permissions.all()
                ),
            }
        )
    return render(
        request,
        "webui/special/group_rights.html",
        {"rows": rows, "everyone": GROUP_METADATA["*"]},
    )


def _resolve_target(value: str):
    """Resolve a username, IP address or CIDR range for block actions.

    Returns:
        ``("user", user)``, ``("ip", address)`` or ``("range", cidr)``.

    Raises:
        InvalidBlock: If the value matches none of the three forms.
    """
    user = WikiUser.objects.filter(username__iexact=value, is_deleted=False).first()
    if user is not None:
        return "user", user
    try:
        return "ip", str(ipaddress.ip_address(value))
    except ValueError:
        pass
    try:
        return "range", Block.normalize_range(value)
    except ValueError as exc:
        raise InvalidBlock("Enter a username, an IP address or a CIDR range.") from exc


def _active_blocks(kind: str, target) -> list[Block]:
    """Return the active blocks for a resolved target."""
    if kind == "user":
        return list(Block.active_for(target).select_related("target", "blocked_by"))
    if kind == "ip":
        return Block.active_blocks_for_ip(target)
    return list(Block.active().filter(target_range=target))


def block_view(request: HttpRequest) -> HttpResponse:
    """Place a block on a user, IP address or range."""
    if not can(request.user, "block"):
        return _forbidden(_("You may not block users."))

    initial = {"target": request.GET.get("target", "")}
    form = BlockForm(request.POST or None, initial=initial)
    active: list[Block] = []
    target_label = request.GET.get("target", "")
    resolved = None

    if request.method == "POST" and form.is_valid():
        value = form.cleaned_data["target"].strip()
        target_label = value
        try:
            resolved = _resolve_target(value)
        except InvalidBlock as exc:
            form.add_error("target", exc.message)
        else:
            kind, target = resolved
            if kind == "user" and form.cleaned_data["soft"]:
                form.add_error("soft", _("Soft blocks only apply to IP addresses and ranges."))
            else:
                try:
                    if kind == "user":
                        block_user(
                            target=target,
                            blocked_by=request.user,
                            reason=form.cleaned_data["reason"],
                            expires_at=form.cleaned_data["expires"],
                            autoblock=form.cleaned_data["autoblock"],
                            no_create=form.cleaned_data["no_create"],
                        )
                    else:
                        kwargs = {
                            "blocked_by": request.user,
                            "reason": form.cleaned_data["reason"],
                            "expires_at": form.cleaned_data["expires"],
                            "autoblock": form.cleaned_data["autoblock"],
                            "no_create": form.cleaned_data["no_create"],
                            "soft": form.cleaned_data["soft"],
                        }
                        if kind == "ip":
                            block_ip(ip=target, **kwargs)
                        else:
                            block_ip(range=target, **kwargs)
                except InvalidBlock as exc:
                    form.add_error(None, exc.message)
                else:
                    messages.success(request, _("The block was placed."))
                    return redirect(reverse("wiki-special-listing", kwargs={"listing": "blocks"}))

    if resolved is not None:
        active = _active_blocks(*resolved)
    elif target_label:
        try:
            active = _active_blocks(*_resolve_target(target_label))
        except InvalidBlock:
            active = []

    return render(
        request,
        "webui/special/block.html",
        {"form": form, "active": active, "target_label": target_label},
    )


def unblock_view(request: HttpRequest) -> HttpResponse:
    """Lift active blocks for a user, IP address or range."""
    if not can(request.user, "unblock"):
        return _forbidden(_("You may not unblock users."))

    form = UnblockForm(request.POST or None, initial={"target": request.GET.get("target", "")})
    active: list[Block] = []
    target_label = request.GET.get("target", "")

    if request.method == "POST" and form.is_valid():
        value = form.cleaned_data["target"].strip()
        target_label = value
        try:
            kind, target = _resolve_target(value)
        except InvalidBlock as exc:
            form.add_error("target", exc.message)
        else:
            reason = form.cleaned_data["reason"]
            if kind == "user":
                lifted = unblock_user(
                    target=target,
                    unblocked_by=request.user,
                    reason=reason,
                )
            elif kind == "ip":
                lifted = unblock_ip(unblocked_by=request.user, reason=reason, ip=target)
            else:
                lifted = unblock_ip(unblocked_by=request.user, reason=reason, range=target)
            if lifted:
                messages.success(request, _("The block was lifted."))
            else:
                messages.info(request, _("There was no active block for that target."))
            return redirect(reverse("wiki-special-listing", kwargs={"listing": "blocks"}))

    if target_label:
        try:
            active = _active_blocks(*_resolve_target(target_label))
        except InvalidBlock:
            active = []

    return render(
        request,
        "webui/special/unblock.html",
        {"form": form, "active": active, "target_label": target_label},
    )
