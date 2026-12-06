"""UltraBar X Studio: an open source manager and controller for the Sanyron UltraBarX."""

try:
    from ultrabarx_studio._version import __version__
except ImportError:  # pragma: no cover - only when running from an unbuilt checkout
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]
