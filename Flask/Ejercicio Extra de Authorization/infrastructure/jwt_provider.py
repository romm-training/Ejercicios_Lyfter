import jwt
from datetime import datetime, timedelta, timezone
import uuid
from typing import Any

from exceptions import InvalidTokenError
from token_type import TokenType

_ALGORITHM = "RS256"

class JwtSigner:
    def __init__(
            self,
            private_key: str, 
            issuer: str, 
            audience: str, 
            token_type: str,
            expires_delta: timedelta):
        self._private_key = private_key
        self._issuer = issuer
        self._audience = audience
        self._token_type = token_type
        self._expires_delta = expires_delta
    
    def encode(self, payload: dict[str, Any]) -> str:
        now = datetime.now(timezone.utc)
        claims = dict(payload)
        claims["type"] = self._token_type
        claims["jti"] = str(uuid.uuid4())
        claims["iss"] = self._issuer
        claims["aud"] = self._audience
        claims["iat"] = now
        claims["exp"] = now + self._expires_delta

        return jwt.encode(claims, self._private_key, algorithm=_ALGORITHM)

class JwtVerifier:
    def __init__(self, 
                 public_key: str, 
                 issuer: str, 
                 audience: str, 
                 expected_type: TokenType):
        self._public_key = public_key
        self._issuer = issuer
        self._audience = audience
        self._expected_type = expected_type

    def decode(self, token: str) -> dict[str, Any]:
        try:
            decoded = jwt.decode(
                token, 
                self._public_key,
                algorithms=[_ALGORITHM],
                issuer=self._issuer,
                audience=self._audience,
                options={"require":["exp","iat","iss","aud","sub","type","jti"]}
                )
        except jwt.PyJWTError as e:
            raise InvalidTokenError("Token inválido.") from e

        if decoded["type"] != self._expected_type:
            raise InvalidTokenError("Token inválido.")

        return decoded