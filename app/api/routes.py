from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Product, Category
from ..schemas import ProductRead, ProductFilter

router = APIRouter()


@router.get("/info", response_class=PlainTextResponse)
async def info(db: AsyncSession = Depends(get_db)) -> str:
    """
    Возвращает простым текстом сводку по загруженным данным:
    - количество товаров
    - минимальная/максимальная цена
    - пример ссылки на картинку
    - список категорий
    """
    total_products = await db.scalar(
        select(func.count(Product.id))
    )

    min_price, max_price = (
        await db.execute(
            select(func.min(Product.price), func.max(Product.price))
        )
    ).one()

    # Пример товара с картинкой
    sample_product = (
        await db.scalars(
            select(Product).where(Product.main_image.is_not(None)).limit(1)
        )
    ).first()

    categories = await db.scalars(
        select(Category.name).order_by(Category.name)
    )
    categories_list = [c for c in categories]

    lines = [
        f"Всего товаров: {total_products or 0}",
        f"Минимальная цена: {min_price if min_price is not None else '—'}",
        f"Максимальная цена: {max_price if max_price is not None else '—'}",
        "",
        "Пример основной картинки:",
        f"{sample_product.main_image}" if sample_product else "нет данных",
        "",
        "Категории:",
    ]
    if categories_list:
        lines.extend(f"- {name}" for name in categories_list)
    else:
        lines.append("нет категорий")

    return "\n".join(lines)


@router.get("/products", response_model=list[ProductRead])
async def list_products(
    filters: ProductFilter = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """
    Ручка с фильтрацией по:
    - q: подстрока в названии (ILIKE)
    - min_price / max_price
    - limit/offset — простая пагинация
    """
    stmt = (
        select(Product)
        .options(selectinload(Product.categories))  # подтягиваем категории одним махом
        .order_by(Product.id)
    )

    if filters.q:
        stmt = stmt.where(Product.title.ilike(f"%{filters.q}%"))
    if filters.min_price is not None:
        stmt = stmt.where(Product.price >= filters.min_price)
    if filters.max_price is not None:
        stmt = stmt.where(Product.price <= filters.max_price)

    stmt = stmt.limit(filters.limit).offset(filters.offset)

    result = await db.scalars(stmt)
    products = result.all()
    return products