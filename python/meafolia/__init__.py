"""MeaFolia Python SDK (0.1.0) — zero-dependency public discovery and scheduling client."""
from .client import (
    DEFAULT_MODULE,
    DEFAULT_VERSION,
    MeaFoliaClient,
    MeaFoliaError,
    PublicModuleInfo,
    SlotResult,
    TimeWindow,
    find_common_slot,
    validate_scheduling_input,
)

__version__ = "0.1.0"
__all__ = [
    "__version__",
    "DEFAULT_MODULE",
    "DEFAULT_VERSION",
    "MeaFoliaClient",
    "MeaFoliaError",
    "PublicModuleInfo",
    "SlotResult",
    "TimeWindow",
    "find_common_slot",
    "validate_scheduling_input",
]
