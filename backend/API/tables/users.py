from base.tables import BaseTable
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Integer

class UsersTable(BaseTable):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)  # Define as Integer
    username: Mapped[str] = mapped_column(String(150), unique=True)  # Set a length for strings
    password: Mapped[str] = mapped_column(String(255))  # Define password length
    is_active: Mapped[bool] = mapped_column(default=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str] = mapped_column(String(100), nullable=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)  # Email should also be unique

    # Google integration
    google_id: Mapped[str] = mapped_column(String, unique=True, nullable=True)  # id из Google (sub)
    picture: Mapped[str] = mapped_column(String, nullable=True)                 # аватарка из Google