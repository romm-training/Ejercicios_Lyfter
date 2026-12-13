from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from exceptions import NotFoundError
from models.user_model import User
from repositories.base_repository import BaseRepository

class UserRepository(BaseRepository[User]):
    updatable = frozenset({"username", "password"})
    load_options = (selectinload(User.contacts),)

    def __init__(self, session: Session):
        self._session = session
        super().__init__(session, User)

    def get_by_username(self, username: str) -> User:
        stmt = select(User).where(
            User.username == username
            )
        result = self._session.execute(stmt)
        entity = result.scalar_one_or_none()
        if entity is None:
            raise NotFoundError()
        return entity
