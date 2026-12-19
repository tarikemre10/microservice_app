from contextvars import ContextVar

# İsteğe (ve Aşama 3'te mesaja) ait correlation id. Log formatter buradan okur.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
