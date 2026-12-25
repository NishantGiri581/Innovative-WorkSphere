from contextvars import ContextVar


current_correlation_id = ContextVar("worksphere_correlation_id", default=None)
