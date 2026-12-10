from functools import wraps
from flask import g, request

from exceptions import AuthorizationError, InvalidTokenError
from roles import Role
from services.protocols import TokenVerifier

class AuthenticationGuard:
    def __init__(self, verifier: TokenVerifier) -> None:
        self._verifier = verifier

    def _authenticate(self) -> dict:
        header = request.headers.get("Authorization","")
        parts = header.split()
        if len(parts) != 2 or parts[0] != "Bearer":
            raise InvalidTokenError()
        payload = self._verifier.decode(parts[1])
        g.current_user = payload
        return payload

    def require_authentication(self, view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            self._authenticate()
            return view(*args, **kwargs)
        return wrapper

    def require_role(self, *roles: Role):
        def decorator(view):
            @wraps(view)
            def wrapper(*args, **kwargs):
                payload = self._authenticate()
                if payload.get("role") not in roles:
                    raise AuthorizationError()
                return view(*args, **kwargs)
            return wrapper
        return decorator
