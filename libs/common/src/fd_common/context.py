from contextvars import ContextVar

# İsteğe ya da işlenen mesaja ait correlation id. Log formatter ve mesaj zarfı buradan okur.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_service_name = "unknown"


def set_service_name(name: str) -> None:
    """create_app tarafından bir kez çağrılır; mesajların `source` alanına yazılır."""
    global _service_name
    _service_name = name


def get_service_name() -> str:
    return _service_name
