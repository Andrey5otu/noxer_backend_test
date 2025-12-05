from datetime import datetime
from typing import List

from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Базовый класс моделей для Declarative ORM."""
    # Разрешаем использовать старый стиль аннотаций (без Mapped[])
    __allow_unmapped__ = True


class Category(Base):
    """
    Категория товара.
    Внешние ID и названия могут приходить из стороннего API.
    """
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, autoincrement=False)  # внешний id
    name = Column(String(255), nullable=False, unique=True)

    products: List["Product"] = relationship(
        "Product",
        secondary="product_categories",
        back_populates="categories",
        lazy="selectin",  # заранее подгружаем продукты, чтобы не дергать БД при сериализации
    )


class Product(Base):
    """
    Товар из каталога.
    Храним базовые поля + исходный JSON целиком (raw_data),
    чтобы не потерять ничего из чужого API.
    """
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, autoincrement=False)  # внешний id
    title = Column(String(512), nullable=False, index=True)
    price = Column(Numeric(12, 2), nullable=True)
    old_price = Column(Numeric(12, 2), nullable=True)
    # Основная картинка
    main_image = Column(String(1024), nullable=True)
    # Признак, что товар на главной
    is_on_main = Column(Boolean, default=False, nullable=False)

    # Сырой JSON с полным ответом API по товару
    raw_data = Column(JSON, nullable=False)

    created_at = Column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    categories = relationship(
        "Category",
        secondary="product_categories",
        back_populates="products",
        lazy="selectin",  # заранее подгружаем категории, чтобы избежать MissingGreenlet
    )


class ProductCategory(Base):
    """
    Связка many-to-many: продукты ↔ категории.
    Каскадное удаление: при удалении продукта его связи удаляются.
    """
    __tablename__ = "product_categories"

    product_id = Column(
        Integer,
        ForeignKey("products.id", ondelete="CASCADE"),
        primary_key=True,
    )
    category_id = Column(
        Integer,
        ForeignKey("categories.id", ondelete="CASCADE"),
        primary_key=True,
    )