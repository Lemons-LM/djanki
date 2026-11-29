"""Revision API views."""

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import RevisionSerializer
from apps.api.serializers.revisions import serialize_slots
from apps.core.models.revision import Revision
from apps.core.permissions import require
from apps.core.services.diff import diff_revisions
from apps.core.services.revisions import resolve_revision


class RevisionDetailView(APIView):
    """Look up a revision by global revid or readable slug."""

    serializer_class = RevisionSerializer

    def get(self, request, lookup: str):
        """Return a revision and its slot map."""
        revision = resolve_revision(lookup)
        require(request.user, "read", revision.page)
        return Response(RevisionSerializer(revision).data)


class RevisionSlotsView(APIView):
    """Return only the slot map for a revision."""

    serializer_class = RevisionSerializer

    def get(self, request, lookup: str):
        """Return each slot's content."""
        revision = resolve_revision(lookup)
        require(request.user, "read", revision.page)
        return Response(
            {
                "revid": revision.pk,
                "slug": revision.slug,
                "slots": serialize_slots(revision),
            }
        )


class RevisionDiffView(APIView):
    """Compare two revisions slot by slot."""

    serializer_class = None

    def get(self, request, lookup: str):
        """Diff ``lookup`` against ``?against=`` (default: its parent revision)."""
        new_revision = resolve_revision(lookup)
        require(request.user, "read", new_revision.page)

        against = request.query_params.get("against")
        old_revision: Revision | None
        if against:
            old_revision = resolve_revision(against)
            require(request.user, "read", old_revision.page)
        else:
            old_revision = new_revision.parent_revision
            if old_revision is None:
                return Response(
                    {
                        "from": None,
                        "to": {"revid": new_revision.pk, "slug": new_revision.slug},
                        "slots": {},
                        "detail": "The revision has no parent to compare against",
                    }
                )

        assert old_revision is not None  # both branches above guarantee a revision
        return Response(diff_revisions(old_revision, new_revision))
