from django.apps import AppConfig
from django.conf import settings


def create_parser(service_url: str | None = None, token: str = ""):
    """Return the configured parser implementation.

    ``DJANKI_PARSER_SERVICE_URL`` selects the Rust service; without it the
    in-process regex engine remains the development and test fallback.
    """
    from apps.core.services.parser import WikitextParser
    from apps.parser.engine import RegexWikitextParser
    from apps.parser.remote import RemoteWikitextParser

    parser: WikitextParser
    if service_url:
        parser = RemoteWikitextParser(service_url, token=token)
    else:
        parser = RegexWikitextParser()
    return parser


class ParserConfig(AppConfig):
    name = "apps.parser"

    def ready(self):
        """Register the parser implementation at the core boundary."""
        from apps.core.services.parser import register_wikitext_parser

        register_wikitext_parser(
            create_parser(
                getattr(settings, "DJANKI_PARSER_SERVICE_URL", ""),
                getattr(settings, "DJANKI_INTERNAL_TOKEN", ""),
            )
        )
