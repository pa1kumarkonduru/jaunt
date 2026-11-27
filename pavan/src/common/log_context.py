"""Context shared by routing diagnostics within one HTTP request."""

from contextvars import ContextVar

route_request_id: ContextVar[str] = ContextVar("route_request_id", default="-")
