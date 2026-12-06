"""Public extension-facing hook registration API.

The legacy functions are kept for in-tree apps and older extensions. New plugins
should subclass :class:`apps.extension.plugins.Plugin`, use ``@hookimpl`` and
register through the :class:`~apps.extension.plugins.PluginAPI` handed to
``Plugin.setup``.
"""

from apps.core.hooks import (
    HOOK_NAMES,
    apply_filters,
    dispatch_hook,
    emit,
    emit_operation,
    hook_registry,
    register_hook,
    registered_hooks,
    unregister_hook,
)
from apps.extension.plugins import (
    FunctionPlugin,
    HookImplMarker,
    Plugin,
    PluginAPI,
    PluginCapabilityError,
    PluginDependencyError,
    PluginEntry,
    PluginError,
    PluginLoadError,
    hookimpl,
    load_plugins,
    plugin_summary,
    register_plugin,
    registered_plugins,
    reset_plugins,
)

__all__ = [
    "HOOK_NAMES",
    "FunctionPlugin",
    "HookImplMarker",
    "Plugin",
    "PluginAPI",
    "PluginCapabilityError",
    "PluginDependencyError",
    "PluginEntry",
    "PluginError",
    "PluginLoadError",
    "apply_filters",
    "dispatch_hook",
    "emit",
    "emit_operation",
    "hook_registry",
    "hookimpl",
    "load_plugins",
    "plugin_summary",
    "register_hook",
    "register_plugin",
    "registered_hooks",
    "registered_plugins",
    "reset_plugins",
    "unregister_hook",
]
