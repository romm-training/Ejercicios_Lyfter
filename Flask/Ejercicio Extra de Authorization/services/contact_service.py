from collections.abc import Callable

from exceptions import NotFoundError
from dtos.contact_dto import ContactDTO, ContactCreateDTO, ContactUpdateDTO
from models.contact_model import Contact
from repositories.unit_of_work import UnitOfWork

class ContactService:
    def __init__(self, uow_factory: Callable[[], UnitOfWork]):
        self._uow_factory = uow_factory

    def get_all(self) -> list[ContactDTO]:
        with self._uow_factory() as uow:
            contacts = uow.contacts.get_all()
            return [ContactDTO.model_validate(contact) for contact in contacts]

    def get_by_id(self, contact_id: int, user_id: int | None = None) -> ContactDTO:
        with self._uow_factory() as uow:
            contact = uow.contacts.get_by_id(contact_id)
            if user_id is not None and contact.user_id != user_id:
                raise NotFoundError()
            return ContactDTO.model_validate(contact)

    def get_all_by_user_id(self, user_id: int) -> list[ContactDTO]:
        with self._uow_factory() as uow:
            contacts = uow.contacts.get_by_user_id(user_id)
            return [ContactDTO.model_validate(contact) for contact in contacts]

    def create(
            self, 
            user_id: int,
            data: ContactCreateDTO
            ) -> ContactDTO:
        with self._uow_factory() as uow:
            created = uow.contacts.create(
                Contact(
                    user_id = user_id,
                    name = data.name,
                    phone = data.phone,
                    email = data.email
                )
            )
            uow.commit()
            return ContactDTO.model_validate(created)

    def update(self, contact_id: int, data: ContactUpdateDTO) -> ContactDTO:
        with self._uow_factory() as uow:
            updated = uow.contacts.update(
                contact_id,
                data.model_dump(
                    exclude_unset=True,
                    exclude_none=True
                )
            )
            uow.commit()
            return ContactDTO.model_validate(updated)

    def delete(self, contact_id: int, user_id: int | None = None) -> None:
        with self._uow_factory() as uow:
            contact = uow.contacts.get_by_id(contact_id)
            if user_id is not None and contact.user_id != user_id:
                raise NotFoundError()
            uow.contacts.delete(contact_id)
            uow.commit()
