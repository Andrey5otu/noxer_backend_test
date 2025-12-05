from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class CategoryRead(BaseModel):
    """Pydantic-схема категории для ответов API."""
    id: int
    name: str

    # Разрешаем строить модель из ORM-объектов SQLAlchemy
    model_config = ConfigDict(from_attributes=True)


class ProductRead(BaseModel):
    """Pydantic-схема товара для ответов API."""
    id: int
    title: str
    price: Optional[float] = None
    old_price: Optional[float] = None
    main_image: Optional[str] = None
    is_on_main: bool = False
    categories: List[CategoryRead] = []

    model_config = ConfigDict(from_attributes=True)


class ProductFilter(BaseModel):
    """
    Pydantic-схема фильтров для эндпоинта /products.
    Используется как Depends() в роутере.
    """
    q: Optional[str] = None          # поиск по названию
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    limit: int = 50                  # простая пагинация
    offset: int = 0