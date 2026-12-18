from sqlalchemy import select, update
from sqlalchemy.orm import Session

from exceptions import NotFoundError
from models.refresh_token_model import RefreshToken
from repositories.base_repository import BaseRepository

class RefreshTokenRepository(BaseRepository[RefreshToken]):
    updatable = frozenset({"revoked"})

    def __init__(self, session: Session):
        self._session = session
        super().__init__(session, RefreshToken)

    def get_by_jti(self, jti: str) -> RefreshToken:
        stmt = select(RefreshToken).where(
            RefreshToken.jti == jti
            )
        result = self._session.execute(stmt)
        entity = result.scalar_one_or_none()
        if entity is None:
            raise NotFoundError()
        return entity

    def revoke_all_for_user(self, user_id: int) -> None:
        stmt = update(RefreshToken).where(
            RefreshToken.user_id == user_id
        ).values(revoked=True)
        self._session.execute(stmt)