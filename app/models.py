from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db

# aggiunto Table e user_roles per passare User <-> Role
user_roles = Table(
    "user_roles",
    db.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)

class Role(db.Model):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    users: Mapped[list["User"]] = relationship(back_populates="role")
    # aggiunto User con la relazione roles 
    members: Mapped[list["User"]] = relationship(
        secondary=user_roles,
        back_populates="roles",
    )
    
    def __repr__(self) -> str:
        return f"<Role {self.name}>"


class User(db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    role: Mapped["Role"] = relationship(back_populates="users")
    # agiunta Role con la relazione roles [User-Role]
    roles: Mapped[list["Role"]] = relationship(
        secondary=user_roles,
        back_populates="members"
    )
    bookings: Mapped[list["Booking"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )

    # agiunto gli helper role_names() e has_role()
    
    def role_names(self) -> list[str]:
        '''Restituisce l'elenco univoco dei nomi ruolo assegnati all'utente'''
        names: list[str] = []
        for r in self.roles:
            if r.name not in names:
                names.append(r.name)
        if self.role is not None and self.role.name not in names:
            names.append(self.role.name)
        return names
    # x [User-Role]
    def has_role(self, role_name: str) -> bool:
        return role_name in self.role_names()
    
    def __repr__(self) -> str:
        return f"<User {self.username}>"


class Booking(db.Model):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    # aggiunta la collonna service_type
    service_type: Mapped[str] = mapped_column(String(40), default="standard", nullable=False)
    booking_date: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="bookings")

    def __repr__(self) -> str:
        return f"<Booking {self.id}: {self.title}>"