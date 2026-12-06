# Entry-point plugins with declared capabilities

**Status:** accepted

## Decision

pip-installable packages discovered via entry points, handed a narrow `PluginContext`; built-ins use the same API so it stays honest. Unlike the declarative-JSON-only model of the closed reference.
