"""Service-to-service endpoints under ``/internal/v1/``.

These routes are not part of the public API and are excluded from the OpenAPI
schema. They require the shared token in ``DJANKI_INTERNAL_TOKEN``; when the
setting is empty the routes behave as if they do not exist. Deployments must also
keep ``/internal/`` out of the public ingress (ADR 0014).
"""

from __future__ import annotations

import hmac

from django.conf import settings
from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.services.parser import (
    PARSER_CONTRACT_NAME,
    PARSER_CONTRACT_VERSION,
    parse_wikitext,
)


class InternalParseRequestSerializer(serializers.Serializer):
    """Request body for the internal parse endpoint."""

    wikitext = serializers.CharField(allow_blank=True, trim_whitespace=False)


class InternalParseView(APIView):
    """Parse wikitext through the registered engine and return contract v1 facts."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = []
    parser_classes = [JSONParser]

    @extend_schema(exclude=True)
    def post(self, request):
        """Return the parse-v1 response for the supplied wikitext."""
        _require_internal_token(request)
        serializer = InternalParseRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        parsed = parse_wikitext(serializer.validated_data["wikitext"])
        response = Response(
            {
                "redirect_target": parsed.redirect_target,
                "link_targets": parsed.link_targets,
                "template_targets": parsed.template_targets,
            }
        )
        response["X-Djanki-Contract"] = f"{PARSER_CONTRACT_NAME}/{PARSER_CONTRACT_VERSION}"
        return response


def _require_internal_token(request) -> None:
    """Reject calls unless the shared internal token matches.

    Raises:
        Http404: If no token is configured, so the endpoint looks absent.
        PermissionDenied: If the caller's token is missing or wrong.
    """
    configured = getattr(settings, "DJANKI_INTERNAL_TOKEN", "")
    if not configured:
        raise Http404
    provided = request.headers.get("X-Djanki-Internal-Token", "")
    if not hmac.compare_digest(provided, str(configured)):
        raise PermissionDenied("A valid internal token is required")
