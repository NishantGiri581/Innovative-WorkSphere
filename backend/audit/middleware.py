import uuid

from audit.context import current_correlation_id


class AuditCorrelationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        supplied_id = request.headers.get("X-Request-ID", "")
        try:
            correlation_id = uuid.UUID(supplied_id)
        except (TypeError, ValueError, AttributeError):
            correlation_id = uuid.uuid4()

        request.audit_correlation_id = correlation_id
        context_token = current_correlation_id.set(correlation_id)
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = str(correlation_id)
            return response
        finally:
            current_correlation_id.reset(context_token)
