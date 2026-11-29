from django.apps import AppConfig


class ParserConfig(AppConfig):
    name = "apps.parser"

    def ready(self):
        """Register the wikitext engine at the core parser boundary."""
        from apps.core.services.parser import register_wikitext_parser
        from apps.parser.engine import RegexWikitextParser

        register_wikitext_parser(RegexWikitextParser())
