from typing import Any, Generic, Sequence, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from exceptions import ConflictError, NotFoundError
from infrastructure.db import Base

T = TypeVar("T", bound=Base)

class BaseRepository(Generic[T]):
    updatable = frozenset()
    load_options = ()

    def __init__(self, session: Session, model: type[T]) -> None:
        self._session = session
        self._model = model

    def get_all(self) -> Sequence[T]:
        query = select(self._model).options(
            *self.load_options
            )
        result = self._session.execute(query)
        return result.scalars().all()

    def get_by_id(self, entity_id: int) -> T:
        query = select(self._model).options(
            *self.load_options
            ).where(
                self._model.id == entity_id
            )
        result = self._session.execute(query)
        entity = result.scalar_one_or_none()
        if entity is None:
            raise NotFoundError()
        return entity

    def create(self, entity: T) -> T:
        self._session.add(entity)
        try:
            self._session.flush()
        except IntegrityError as e:
            raise ConflictError from e

        return entity

    def update(self, entity_id: int, data: dict[str, Any]) -> T:
        entity = self.get_by_id(entity_id)
        for key, value in data.items():
            if key in self.updatable:
                setattr(entity, key, value)
        try:
            self._session.flush()
        except IntegrityError as e:
            raise ConflictError() from e
        return entity

    def delete(self, entity_id: int) -> None:
        entity = self.get_by_id(entity_id)
        try:
            self._session.delete(entity)
            self._session.flush()
        except IntegrityError as e:
            raise ConflictError() from e
        