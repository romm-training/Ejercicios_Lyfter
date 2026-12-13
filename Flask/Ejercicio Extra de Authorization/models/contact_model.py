from sqlalchemy import String, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import TYPE_CHECKING

from infrastructure.db import Base

if TYPE_CHECKING:
    from models.user_model import User

class Contact(Base):
    __tablename__ = "contact"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id"), 
        nullable=False,
        index=True
    )
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )
    phone: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )
    email: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )
    user: Mapped["User"] = relationship(
        back_populates="contacts"
        )

