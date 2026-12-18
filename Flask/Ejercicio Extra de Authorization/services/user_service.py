from collections.abc import Callable

from dtos.user_dto import UserDTO, UserCreateDTO, UserUpdateDTO
from models.user_model import User
from repositories.unit_of_work import UnitOfWork
from services.protocols import PasswordHasher

class UserService:
    def __init__(
            self, 
            uow_factory: Callable[[], UnitOfWork],
            hasher: PasswordHasher
            ):
        self._uow_factory = uow_factory
        self._hasher = hasher

    def get_all(self) -> list[UserDTO]:
        with self._uow_factory() as uow:
            users = uow.users.get_all()
            return [UserDTO.model_validate(user) for user in users]

    def get_by_id(self, user_id: int) -> UserDTO:
        with self._uow_factory() as uow:
            user = uow.users.get_by_id(user_id)
            return UserDTO.model_validate(user)

    def create(self, data: UserCreateDTO) -> UserDTO:
        with self._uow_factory() as uow:
            saved_hash = self._hasher.hash(data.password)
            user = User(
                username=data.username, 
                password=saved_hash
                )
            created = uow.users.create(user)
            uow.commit()
            return UserDTO.model_validate(created)

    def update(self, user_id: int, data: UserUpdateDTO) -> UserDTO:
        with self._uow_factory() as uow:
            changes = data.model_dump(
                exclude_unset=True, 
                exclude_none=True
                )

            if "password" in changes:
                changes["password"] = self._hasher.hash(changes["password"])
            
            updated = uow.users.update(
                user_id,
                changes
            )
            uow.commit()
            return UserDTO.model_validate(updated)

    def delete(self, user_id: int) -> None:
        with self._uow_factory() as uow:
            uow.users.delete(user_id)
            uow.commit()