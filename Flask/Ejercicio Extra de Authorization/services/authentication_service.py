from collections.abc import Callable
from datetime import datetime, timezone

from dtos.user_dto import UserDTO, UserLoginDTO
from dtos.auth_dto import LoginHistoryDTO, RefreshTokenDTO, TokenDTO
from exceptions import InvalidCredentialsError, InvalidTokenError, NotFoundError
from models.login_history_model import LoginHistory
from models.refresh_token_model import RefreshToken
from repositories.unit_of_work import UnitOfWork
from services.protocols import PasswordHasher, TokenSigner, TokenVerifier

class AuthenticationService:
    def __init__(
        self, 
        uow_factory: Callable[[], UnitOfWork],
        hasher: PasswordHasher,
        access_signer: TokenSigner,
        refresh_signer: TokenSigner,
        refresh_verifier: TokenVerifier
    ):
        self._uow_factory = uow_factory
        self._hasher = hasher
        self._access_signer = access_signer
        self._refresh_signer = refresh_signer
        self._refresh_verifier = refresh_verifier

    def _issue_tokens(self, uow: UnitOfWork, user_id: int, role: str) -> TokenDTO:
        access_token = self._access_signer.encode(
            {"sub": str(user_id), "role": role}
        )
        refresh_token = self._refresh_signer.encode(
            {"sub": str(user_id)}
        )
        claims = self._refresh_verifier.decode(refresh_token)
        expire = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
        record = RefreshToken(jti=claims["jti"], user_id=user_id, expires_at=expire)
        uow.refresh_tokens.create(record)
        return TokenDTO(
            access_token=access_token,
            refresh_token=refresh_token
            )

    def _record_login(
        self, uow: UnitOfWork, user_id: int | None, ip: str, success: bool
    ) -> None:
        uow.login_history.create(
            LoginHistory(user_id=user_id, ip_address=ip, success=success)
        )
        uow.commit()

    def login(self, data: UserLoginDTO, ip: str) -> TokenDTO:
        with self._uow_factory() as uow:
            try:
                user = uow.users.get_by_username(data.username)
            except NotFoundError as e:
                self._record_login(uow, None, ip, False)
                raise InvalidCredentialsError()

            if not self._hasher.verify(data.password, user.password):
                self._record_login(uow, user.id, ip, False)
                raise InvalidCredentialsError()

            tokens = self._issue_tokens(uow, user.id, user.role)
            self._record_login(uow, user.id, ip, True)
            return tokens

    def get_login_history(self, user_id: int) -> list[LoginHistoryDTO]:
        with self._uow_factory() as uow:
            uow.users.get_by_id(user_id)
            rows = uow.login_history.get_by_user_id(user_id)
            return [LoginHistoryDTO.model_validate(r) for r in rows]

    def logout(self, data: RefreshTokenDTO) -> None:
        claims = self._refresh_verifier.decode(data.refresh_token)
        with self._uow_factory() as uow:
            try:
                saved = uow.refresh_tokens.get_by_jti(claims["jti"])
            except NotFoundError:
                return

            uow.refresh_tokens.update(saved.id, {"revoked": True})
            uow.commit()

    def refresh(self, data: RefreshTokenDTO) -> TokenDTO:
        claims = self._refresh_verifier.decode(data.refresh_token)
        with self._uow_factory() as uow:
            try:
                saved = uow.refresh_tokens.get_by_jti(claims["jti"])
            except NotFoundError:
                raise InvalidTokenError()

            if saved.revoked:
                uow.refresh_tokens.revoke_all_for_user(saved.user_id)
                uow.commit()
                raise InvalidTokenError()

            try:
                user = uow.users.get_by_id(saved.user_id)
            except NotFoundError:
                raise InvalidTokenError()

            uow.refresh_tokens.update(saved.id, {"revoked": True})
            tokens = self._issue_tokens(uow, user.id, user.role)
            uow.commit()
        return tokens
