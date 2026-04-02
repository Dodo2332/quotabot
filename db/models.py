from sqlalchemy import BigInteger, Boolean, Column, Float, ForeignKey, Text, TIMESTAMP
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    telegram_id = Column(BigInteger, primary_key=True)
    business_name = Column(Text, nullable=False)
    vat_number = Column(Text, nullable=False)
    address = Column(Text, nullable=False)
    email = Column(Text, nullable=False)
    phone = Column(Text, nullable=False)
    logo_path = Column(Text, nullable=True)
    onboarded = Column(Boolean, default=False)
    created_at = Column(TIMESTAMP, server_default=func.now())

    quotes = relationship("Quote", back_populates="user")


class Quote(Base):
    __tablename__ = "quotes"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.telegram_id"), nullable=False)
    client_name = Column(Text, nullable=False)
    items = Column(JSONB, nullable=False)
    total = Column(Float, nullable=False)
    payment_terms = Column(Text, nullable=False)
    created_at = Column(TIMESTAMP, server_default=func.now())
    pdf_path = Column(Text, nullable=True)
    quote_number = Column(Text, nullable=False)

    user = relationship("User", back_populates="quotes")
