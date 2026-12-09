"""Sandboxed Lua execution for MediaWiki-style ``{{#invoke}}`` modules.

The runtime is provided by the optional ``lupa`` dependency (the ``lua`` extra).
When it is missing, callers receive ``LuaModuleError`` and the template engine
degrades to empty output instead of failing the request.

Only a documented subset of the Scribunto API is exposed: ``frame.args``,
``frame:getParent()``, ``frame:getTitle()``, ``frame:expandTemplate``,
``frame:callParserFunction`` and ``mw.text`` / ``mw.ustring`` / ``mw.title`` /
``mw.log`` / ``mw.site``. Modules are trusted code: only users who can edit the
Module namespace can publish them.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

MAX_LUA_MEMORY_BYTES = 64 * 1024 * 1024
MAX_LUA_INSTRUCTIONS = 5_000_000

try:  # pragma: no cover - exercised through the optional dependency
    from lupa import LuaError, LuaRuntime
except ImportError:  # pragma: no cover - the fallback path is tested explicitly
    LuaError = Exception
    LuaRuntime = None

LUPA_AVAILABLE = LuaRuntime is not None


class LuaModuleError(Exception):
    """Raised when a module cannot be loaded, called or executed."""


def _table_value(table: Any, key: str) -> Any:
    """Read ``key`` from a Lua table or Python mapping, returning ``None`` when absent."""
    try:
        return table[key]
    except (KeyError, TypeError):
        return None


def _string_map(table: Any) -> dict[str, str]:
    """Convert a Lua args table into a string-keyed dictionary."""
    if table is None:
        return {}
    if isinstance(table, Mapping):
        return {str(key): str(value) for key, value in table.items()}
    keys = getattr(table, "keys", None)
    if callable(keys):
        return {str(key): str(table[key]) for key in keys()}
    return {}


def _string_list(table: Any) -> list[str]:
    """Convert a Lua sequence table into a list of strings."""
    if table is None:
        return []
    if isinstance(table, Mapping):
        return [str(value) for value in table.values()]
    try:
        return [str(table[index]) for index in range(1, len(table) + 1)]
    except (TypeError, KeyError):
        return []


@dataclass
class LuaFrame:
    """The frame a module sees: its invoke arguments and the calling template.

    ``expand`` and ``call_function`` are injected by the template engine so a
    module can transclude pages and call parser functions without importing the
    engine (which would create a cycle).
    """

    args: Any = field(default_factory=dict)
    title: str = ""
    parent: LuaFrame | None = None
    expand: Callable[[str, dict[str, str], LuaFrame | None], str] | None = None
    call_function: Callable[[str, list[str], LuaFrame | None], str] | None = None

    def getParent(self, *_args: object) -> LuaFrame | None:
        """Return the calling frame (``nil`` for a top-level invoke)."""
        return self.parent

    def getTitle(self, *_args: object) -> str:
        """Return the full title of the module or template being expanded."""
        return self.title

    def expandTemplate(self, spec: Any) -> str:
        """Expand a template requested by a module as ``{title=..., args={...}}``."""
        if self.expand is None:
            return ""
        title = _table_value(spec, "title")
        arguments = _string_map(_table_value(spec, "args"))
        if not isinstance(title, str) or not title.strip():
            return ""
        return self.expand(title.strip(), arguments, self)

    def callParserFunction(self, spec: Any, *extra: Any) -> str:
        """Call a parser function from a module.

        Accepts Scribunto's ``{name=..., args={...}}`` table and the legacy
        ``name, {args...}`` form.
        """
        if self.call_function is None:
            return ""
        if extra:
            name = spec
            arguments = _string_list(extra[0])
        else:
            name = _table_value(spec, "name")
            arguments = _string_list(_table_value(spec, "args"))
        if not isinstance(name, str) or not name.strip():
            return ""
        return self.call_function(name.strip(), arguments, self)


class LuaModuleRuntime:
    """A per-expansion Lua runtime with a cached module table and a sandbox.

    One runtime is reused for every module invoked while expanding one page, so
    modules can keep module-level state for the duration of that page render.
    """

    def __init__(
        self,
        *,
        title_api: Callable[[str, int | None], dict[str, Any] | None] | None = None,
        site_name: str = "",
    ) -> None:
        """Create the runtime, apply the sandbox and install the ``mw`` table."""
        if LuaRuntime is None:
            raise LuaModuleError("The optional lupa dependency is not installed")
        self._runtime = LuaRuntime(
            unpack_returned_tuples=True,
            max_memory=MAX_LUA_MEMORY_BYTES,
        )
        self._modules: dict[str, Any] = {}
        self._title_api = title_api
        self._site_name = site_name
        self._index_default = self._runtime.eval(
            "function(t) return setmetatable(t, {__index = function() return '' end}) end"
        )
        self._install_hooks()
        self._sandbox()
        self._install_mw()

    def _sandbox(self) -> None:
        """Remove capabilities that could escape the wiki or the request."""
        globals_ = self._runtime.globals()
        for name in (
            "io",
            "os",
            "package",
            "debug",
            "require",
            "dofile",
            "loadfile",
            "load",
            "loadstring",
            "collectgarbage",
            "coroutine",
            "arg",
        ):
            try:
                del globals_[name]
            except (KeyError, AttributeError):
                continue
        globals_.unpack = globals_.table.unpack

    def _install_hooks(self) -> None:
        """Install an instruction-count hook so runaway modules stop."""
        try:
            self._runtime.execute(
                "local steps = 0\n"
                "debug.sethook(function()\n"
                "  steps = steps + 1000\n"
                f"  if steps > {MAX_LUA_INSTRUCTIONS} then\n"
                "    error('module instruction limit exceeded')\n"
                "  end\n"
                'end, "", 1000)\n'
            )
        except (LuaError, AttributeError):  # pragma: no cover - build dependent
            logger.debug("Lua runtime does not support instruction hooks")

    def _install_mw(self) -> None:
        """Expose the documented ``mw`` subset as real Lua tables."""
        runtime = self._runtime
        text_api = runtime.table_from(
            {
                "trim": lambda value: str(value).strip(),
                "lower": lambda value: str(value).lower(),
                "upper": lambda value: str(value).upper(),
                "len": lambda value: len(str(value)),
                "sub": _lua_text_sub,
                "ucfirst": lambda value: str(value)[:1].upper() + str(value)[1:],
                "lcfirst": lambda value: str(value)[:1].lower() + str(value)[1:],
                "split": lambda value, separator: runtime.table_from(
                    str(value).split(str(separator))
                ),
            }
        )
        ustring_api = runtime.table_from(
            {
                "len": lambda value: len(str(value)),
                "sub": _lua_text_sub,
                "lower": lambda value: str(value).lower(),
                "upper": lambda value: str(value).upper(),
            }
        )
        site_api = runtime.table_from(
            {
                "siteName": self._site_name,
                "currentVersion": "Djanki",
            }
        )
        mw = runtime.table_from(
            {
                "text": text_api,
                "ustring": ustring_api,
                "site": site_api,
                "log": lambda *values: logger.info("Lua: %s", " ".join(map(str, values))),
                "logObject": lambda value: logger.info("Lua: %r", value),
                "title": runtime.table_from({"new": self._title_new}),
            }
        )
        runtime.globals().mw = mw

    def _title_new(self, text: Any, namespace: Any = None) -> Any:
        """Implement ``mw.title.new`` using the caller-supplied title resolver."""
        if self._title_api is None:
            return None
        try:
            namespace_id = int(namespace) if namespace is not None else None
        except (TypeError, ValueError):
            namespace_id = None
        info = self._title_api(str(text), namespace_id)
        if info is None:
            return None
        return self._runtime.table_from(info)

    def args_table(self, values: Mapping[str, str]) -> Any:
        """Return a Lua table for frame arguments with empty-string defaults.

        Positional arguments are reachable both as ``frame.args[1]`` (numeric key)
        and ``frame.args["1"]`` (string key), matching Scribunto usage.
        """
        data: dict[Any, str] = dict(values)
        for key, value in values.items():
            if key.isdigit():
                data[int(key)] = value
        return self._index_default(self._runtime.table_from(data))

    def call(
        self,
        *,
        module_name: str,
        source: str,
        function_name: str,
        frame: LuaFrame,
    ) -> str:
        """Load ``source`` as a module, call ``function_name(frame)`` and return text.

        Raises:
            LuaModuleError: If the module chunk is not a table, the function is
                missing or not callable, or Lua execution fails.
        """
        module = self._modules.get(module_name)
        if module is None:
            try:
                module = self._runtime.execute(source)
            except Exception as exc:  # noqa: BLE001 - Lua errors are opaque
                raise LuaModuleError(f"{module_name}: {exc}") from exc
            if module is None:
                raise LuaModuleError(f"{module_name} did not return a table")
            self._modules[module_name] = module
        try:
            function = module[function_name]
        except (KeyError, TypeError) as exc:
            raise LuaModuleError(f"{module_name} has no function {function_name!r}") from exc
        if function is None:
            raise LuaModuleError(f"{module_name} has no function {function_name!r}")
        try:
            result = function(frame)
        except Exception as exc:  # noqa: BLE001 - Lua errors are opaque
            raise LuaModuleError(f"{module_name}.{function_name}: {exc}") from exc
        if result is None:
            return ""
        if isinstance(result, bool):
            raise LuaModuleError(f"{module_name}.{function_name} returned a boolean")
        return str(result)


def _lua_text_sub(value: Any, start: Any, length: Any = None) -> str:
    """Implement ``mw.text.sub`` with Lua-style 1-based, possibly negative indexes."""
    text = str(value)
    try:
        first = int(start)
    except (TypeError, ValueError):
        return ""
    if first < 0:
        first = max(0, len(text) + first)
    else:
        first = max(0, first - 1)
    if length is None:
        return text[first:]
    try:
        count = int(length)
    except (TypeError, ValueError):
        return ""
    if count < 0:
        return text[first : len(text) + count]
    return text[first : first + count]
