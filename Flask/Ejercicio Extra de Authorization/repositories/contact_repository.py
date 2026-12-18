from sqlalchemy import select
from sqlalchemy.orm import Session

from exceptions import NotFoundError
from models.contact_model import Contact
from repositories.base_repository import BaseRepository

class ContactRepository(BaseRepository[Contact]):
    updatable = frozenset({"name", "phone","email"})

    def __init__(self, session: Session):
        self._session = session
        super().__init__(session, Contact)

    def get_by_user_id(self, user_id: int) -> list[Contact]:
        stmt = select(Contact).where(
            Contact.user_id == user_id
        ).options(
            *self.load_options
        )
        result = self._session.execute(stmt)
        return result.scalars().all()
