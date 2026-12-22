from contextvars import ContextVar

# Correlation id of the current request or message; read by the log formatter and the envelope.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_service_name = "unknown"


def set_service_name(name: str) -> None:
    """Called once by create_app; written to the `source` field of messages."""
    global _service_name
    _service_name = name


def get_service_name() -> str:
    return _service_name
