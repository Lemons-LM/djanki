"""Template tag for customizable interface text."""

from __future__ import annotations

from django import template
from django.template.base import Node, Parser, Token, token_kwargs
from django.utils.html import conditional_escape

from apps.interface.services.messages import resolve_interface_text

register = template.Library()


class UiNode(Node):
    """Render ``{% ui "key" ... %}`` from the interface-message resolver."""

    def __init__(
        self,
        key_expression,
        default_expression,
        params,
        assignment: str | None,
    ) -> None:
        """Store compiled expressions; all resolution happens at render time."""
        self.key_expression = key_expression
        self.default_expression = default_expression
        self.params = params
        self.assignment = assignment

    def render(self, context) -> str:
        """Resolve the key, interpolate parameters and optionally assign it."""
        key = str(self.key_expression.resolve(context))
        default = (
            str(self.default_expression.resolve(context))
            if self.default_expression is not None
            else None
        )
        params = {name: expression.resolve(context) for name, expression in self.params.items()}
        result = resolve_interface_text(key, default=default, params=params)
        if self.assignment:
            context[self.assignment] = result
            return ""
        return str(conditional_escape(result))


@register.tag("ui")
def do_ui(parser: Parser, token: Token) -> UiNode:
    """Compile ``{% ui "key" ["default"] [name=value ...] [as variable] %}``.

    The key is normally a literal so ``extract_interface_messages`` can discover
    it, but any template expression is accepted at render time.
    """
    bits = token.split_contents()
    if len(bits) < 2:
        raise template.TemplateSyntaxError("{% ui %} requires a message key")

    rest = bits[1:]
    assignment: str | None = None
    if len(rest) >= 2 and rest[-2] == "as":
        assignment = rest[-1]
        rest = rest[:-2]
    if not rest:
        raise template.TemplateSyntaxError("{% ui %} requires a message key")

    key_expression = parser.compile_filter(rest[0])
    index = 1
    default_expression = None
    if index < len(rest) and "=" not in rest[index]:
        default_expression = parser.compile_filter(rest[index])
        index += 1

    params = token_kwargs(rest[index:], parser, support_legacy=False)
    return UiNode(
        key_expression=key_expression,
        default_expression=default_expression,
        params=params,
        assignment=assignment,
    )
