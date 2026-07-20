class ZoteroEnricherError(Exception):
    """Base error for predictable CLI failures."""


class ZoteroConnectionError(ZoteroEnricherError):
    """Raised when Zotero local API cannot be reached or is disabled."""


class CollectionNotFoundError(ZoteroEnricherError):
    """Raised when a collection cannot be uniquely resolved."""


class ConfigurationError(ZoteroEnricherError):
    """Raised when required configuration is invalid."""
