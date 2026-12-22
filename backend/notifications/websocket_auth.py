from http.cookies import SimpleCookie

from django.conf import settings
from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken


def get_active_user(user_id):
    return get_user_model().objects.filter(id=user_id, is_active=True).first() or AnonymousUser()


class WebSocketJWTAuthMiddleware:
    """Authenticate WebSockets from a dedicated Sec-WebSocket-Protocol value."""

    token_prefix = "worksphere.jwt."

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        token = next(
            (protocol[len(self.token_prefix):] for protocol in scope.get("subprotocols", [])
             if protocol.startswith(self.token_prefix)),
            None,
        )
        cookie_header = next((value for key, value in scope.get("headers", []) if key.lower() == b"cookie"), b"")
        if cookie_header:
            cookies = SimpleCookie()
            cookies.load(cookie_header.decode("latin1"))
            access_cookie = cookies.get(settings.JWT_ACCESS_COOKIE_NAME)
            if access_cookie:
                token = access_cookie.value
        user = AnonymousUser()
        if token:
            try:
                access = AccessToken(token)
                user = await database_sync_to_async(get_active_user)(access["user_id"])
            except (TokenError, KeyError, TypeError, ValueError):
                pass
        authenticated_scope = {**scope, "user": user}
        return await self.inner(authenticated_scope, receive, send)
