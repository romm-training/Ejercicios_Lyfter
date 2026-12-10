from sqlalchemy import String, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import TYPE_CHECKING

from infrastructure.db import Base
from roles import Role

if TYPE_CHECKING:
    from models.contact_model import Contact

class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )
    username: Mapped[String] = mapped_column(
        String(30),
        unique=True,
        nullable=False
    )
    password: Mapped[String] = mapped_column(
        String(255),
        nullable=False
    )
    role: Mapped[String] = mapped_column(
        String(20),
        nullable=False,
        default=Role.USER.value
    )

    contacts: Mapped[list["Contact"]] = relationship(
        back_populates="user"
    )
