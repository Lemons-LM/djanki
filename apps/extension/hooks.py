"""Public extension-facing hook registration API."""

from apps.core.hooks import HOOK_NAMES, register_hook, registered_hooks, unregister_hook

__all__ = ["HOOK_NAMES", "register_hook", "registered_hooks", "unregister_hook"]
