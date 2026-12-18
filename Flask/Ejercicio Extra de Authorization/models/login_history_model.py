from datetime import datetime, timezone
from sqlalchemy import String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db import Base

class LoginHistory(Base):
    __tablename__ = "login_history"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id"),
        nullable=True,
        index=True
    )
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    ip_address: Mapped[str] = mapped_column(
        String(45),
        nullable=False
    )
    success: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False
    )
