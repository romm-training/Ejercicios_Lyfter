from typing import Protocol, Any

class PasswordHasher(Protocol):
    def hash(password: str) -> str:
        ...

    def verify(password: str, hashed: str) -> bool:
        ...

class TokenSigner(Protocol):
    def encode(payload: dict[str, any]) -> str:
        ...

class TokenVerifier(Protocol):
    def decode(token: str) -> dict[str, Any]:
        ...