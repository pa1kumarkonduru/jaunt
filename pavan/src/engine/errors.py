"""Errors raised when a requested pedestrian route cannot be safely computed."""


class RoutingError(Exception):
    """Base class for expected routing failures."""


class SnapError(RoutingError):
    """Raised when an endpoint is not close enough to a routable network node."""


class RouteUnavailableError(RoutingError):
    """Raised when neither the local graph nor a configured fallback can route."""
