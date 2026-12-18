from sqlalchemy.orm import Session, sessionmaker

from repositories.user_repository import UserRepository
from repositories.contact_repository import ContactRepository
from repositories.refresh_token_repository import RefreshTokenRepository
from repositories.login_history_repository import LoginHistoryRepository

class UnitOfWork:
    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory
        self._session = None

    def __enter__(self) -> "UnitOfWork":
        self._session = self._session_factory()
        self.contacts = ContactRepository(self._session)
        self.users = UserRepository(self._session)
        self.refresh_tokens = RefreshTokenRepository(self._session)
        self.login_history = LoginHistoryRepository(self._session)

        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is not None:
                self._session.rollback()
        finally:
            self._session.close()

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()
