from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.login_history_model import LoginHistory
from repositories.base_repository import BaseRepository

class LoginHistoryRepository(BaseRepository[LoginHistory]):
    def __init__(self, session: Session):
        super().__init__(session, LoginHistory)

    def get_by_user_id(self, user_id: int) -> Sequence[LoginHistory]:
        stmt = select(LoginHistory).where(
            LoginHistory.user_id == user_id
        ).order_by(LoginHistory.attempted_at.desc())
        return self._session.execute(stmt).scalars().all()
