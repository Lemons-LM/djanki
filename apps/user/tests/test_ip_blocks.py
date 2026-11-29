"""Tests for IP and range blocks, their services and the middleware."""

import pytest
from django.db import IntegrityError
from django.test import Client

from apps.user.exceptions import InvalidBlock
from apps.user.models import Block
from apps.user.services.blocks import block_ip, block_user, unblock_ip

pytestmark = pytest.mark.django_db


def test_single_ip_block_matches_address(user):
    """A single-IP block covers exactly that address."""
    block_ip(blocked_by=user, ip="203.0.113.9", reason="vandalism")
    assert len(Block.active_blocks_for_ip("203.0.113.9")) == 1
    assert Block.active_blocks_for_ip("203.0.113.10") == []
    assert Block.active_blocks_for_ip("not-an-ip") == []


def test_range_block_matches_cidr(user):
    """A /24 range covers its addresses and normalizes at write time."""
    block = block_ip(blocked_by=user, range="203.0.113.77/24")
    assert block.target_range == "203.0.113.0/24"
    assert len(Block.active_blocks_for_ip("203.0.113.200")) == 1
    assert Block.active_blocks_for_ip("203.0.114.1") == []


def test_range_width_bounds(user):
    """Over-broad ranges and malformed CIDR are rejected."""
    with pytest.raises(InvalidBlock):
        block_ip(blocked_by=user, range="0.0.0.0/8")
    with pytest.raises(InvalidBlock):
        block_ip(blocked_by=user, range="::/0")
    with pytest.raises(InvalidBlock):
        block_ip(blocked_by=user, range="nonsense")
    with pytest.raises(InvalidBlock):
        block_ip(blocked_by=user, ip="203.0.113.9", range="203.0.113.0/24")
    with pytest.raises(InvalidBlock):
        block_ip(blocked_by=user)


def test_unblock_ip_lifts_matching_rows(user):
    """Only the matching target's blocks are lifted."""
    block_ip(blocked_by=user, ip="203.0.113.9")
    block_ip(blocked_by=user, ip="198.51.100.4")
    lifted = unblock_ip(unblocked_by=user, ip="203.0.113.9")
    assert lifted == 1
    assert Block.active_blocks_for_ip("203.0.113.9") == []
    assert len(Block.active_blocks_for_ip("198.51.100.4")) == 1


def test_user_blocks_are_not_ip_blocks(user, django_user_model):
    """User-targeted blocks never match IP lookups."""
    other = django_user_model.objects.create_user(username="bob", password="x")
    block_user(target=other, blocked_by=user)
    assert Block.active_blocks_for_ip("203.0.113.9") == []


def test_exactly_one_target_constraint():
    """The database rejects rows with two targets set."""
    with pytest.raises(IntegrityError):
        Block.objects.create(
            target=None,
            target_ip="203.0.113.9",
            target_range="203.0.113.0/24",
            blocked_by=None,
        )


def test_middleware_rejects_blocked_anonymous_ip(user):
    """Anonymous requests from a blocked IP receive the ip_blocked envelope."""
    block_ip(blocked_by=user, ip="127.0.0.1")
    client = Client()
    response = client.get("/api/v1/pages/", REMOTE_ADDR="127.0.0.1")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ip_blocked"


def test_middleware_allows_other_ips(user):
    """Unblocked anonymous IPs pass through."""
    block_ip(blocked_by=user, ip="203.0.113.9")
    anon = Client()
    response = anon.get("/api/v1/pages/", REMOTE_ADDR="198.51.100.7")
    assert response.status_code == 200


def test_middleware_ignores_session_authenticated_traffic(user):
    """Session-authenticated traffic is governed by user-block checks, not this middleware."""
    block_ip(blocked_by=user, ip="127.0.0.1")
    client = Client()
    client.force_login(user)
    response = client.get("/api/v1/pages/", REMOTE_ADDR="127.0.0.1")
    assert response.status_code == 200


def test_middleware_ignores_token_header(user):
    """Requests carrying an Authorization header skip the anonymous IP check."""
    block_ip(blocked_by=user, ip="127.0.0.1")
    client = Client()
    response = client.get(
        "/api/v1/pages/",
        REMOTE_ADDR="127.0.0.1",
        HTTP_AUTHORIZATION="Token sometoken",
    )
    # The bogus token fails DRF auth, but the middleware itself let it through:
    # anonymous fallback applies only when no credentials are presented.
    assert response.status_code == 403
    assert response.json()["error"]["code"] != "ip_blocked"


def test_blocks_api_roundtrip(api_client, django_user_model):
    """Place, query and lift IP blocks through the REST endpoints."""
    other = django_user_model.objects.create_user(username="carol", password="x")

    placed = api_client.post(
        "/api/v1/blocks/",
        {"target_user_id": other.pk, "reason": "spam"},
        format="json",
    )
    assert placed.status_code == 201
    assert placed.data["target_label"] == f"user:{other.pk}"

    ip_block = api_client.post(
        "/api/v1/blocks/",
        {"target_ip": "203.0.113.9"},
        format="json",
    )
    assert ip_block.status_code == 201
    assert ip_block.data["target_ip"] == "203.0.113.9"

    listed = api_client.get("/api/v1/blocks/ip/?ip=203.0.113.9")
    assert listed.status_code == 200
    assert listed.data["count"] == 1

    lifted = api_client.post(
        "/api/v1/blocks/lift",
        {"target_ip": "203.0.113.9"},
        format="json",
    )
    assert lifted.status_code == 200
    assert lifted.data["unblocked"] == 1


def test_blocks_api_rejects_ambiguous_targets(api_client):
    """Two targets (or none) in one request is a validation error."""
    response = api_client.post(
        "/api/v1/blocks/",
        {"target_ip": "203.0.113.9", "target_range": "203.0.113.0/24"},
        format="json",
    )
    assert response.status_code == 400
