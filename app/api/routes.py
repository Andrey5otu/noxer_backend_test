from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..models import Product, Category, ProductCategory
from ..schemas import ProductRead, ProductFilter

router = APIRouter()


@router.get("/info", response_class=PlainTextResponse)
async def info(db: AsyncSession = Depends(get_db)) -> str:
    """
    Расширенная сводка по загруженным данным.

    Показываем:
    - общую статистику по товарам;
    - статистику по ценам (min / avg / max, без нулевых цен);
    - статистику по картинкам;
    - пример товара с ценой и картинкой;
    - топ категорий с количеством товаров.
    """

    # --- Общая статистика по товарам ---
    total_products = await db.scalar(select(func.count(Product.id)))
    total_products = total_products or 0

    # Сколько товаров на главной
    total_on_main = await db.scalar(
        select(func.count(Product.id)).where(Product.is_on_main.is_(True))
    )
    total_on_main = total_on_main or 0

    # --- Статистика по ценам (только > 0) ---
    price_row = (
        await db.execute(
            select(
                func.min(Product.price),
                func.avg(Product.price),
                func.max(Product.price),
            ).where(
                Product.price.is_not(None),
                Product.price > 0,
            )
        )
    ).one_or_none()

    if price_row:
        min_price, avg_price, max_price = price_row
    else:
        min_price = avg_price = max_price = None

    # --- Статистика по картинкам ---
    products_with_image = await db.scalar(
        select(func.count(Product.id)).where(Product.main_image.is_not(None))
    )
    products_with_image = products_with_image or 0

    # --- Пример товара ---
    sample_product = (
        await db.scalars(
            select(Product)
            .where(Product.main_image.is_not(None))
            .order_by(Product.price.asc().nulls_last())
            .limit(1)
        )
    ).first()

    # --- Топ категорий ---
    category_rows = await db.execute(
        select(
            Category.name,
            func.count(ProductCategory.product_id).label("cnt"),
        )
        .join(ProductCategory, ProductCategory.category_id == Category.id)
        .group_by(Category.id, Category.name)
        .order_by(func.count(ProductCategory.product_id).desc())
        .limit(10)
    )
    category_stats = category_rows.all()

    # --- Формируем человекочитаемый текст ---
    lines: list[str] = []

    lines.append("=== Общая статистика ===")
    lines.append(f"Всего товаров в базе: {total_products}")
    lines.append(f"Товаров на главной:   {total_on_main}")
    lines.append(
        f"Товаров с картинкой:  {products_with_image} "
        if total_products
        else f"Товаров с картинкой:  {products_with_image}"
    )
    lines.append("")

    lines.append("=== Цены (по товарам с ценой > 0) ===")
    if min_price is not None:
        lines.append(f"Минимальная цена: {min_price:.2f}")
        lines.append(f"Средняя цена:     {avg_price:.2f}")
        lines.append(f"Максимальная цена: {max_price:.2f}")
    else:
        lines.append("Цены не заполнены во внешнем API.")
    lines.append("")

    lines.append("=== Пример товара ===")
    if sample_product:
        lines.append(f"ID:    {sample_product.id}")
        lines.append(f"Название: {sample_product.title}")
        if sample_product.price is not None:
            lines.append(f"Цена:  {sample_product.price:.2f}")
        if sample_product.old_price is not None:
            lines.append(f"Старая цена: {sample_product.old_price:.2f}")
        lines.append(
            f"Картинка: {sample_product.main_image or 'нет ссылки'}"
        )
    else:
        lines.append("Не найден ни один товар с картинкой.")
    lines.append("")

    lines.append("=== Топ категорий ===")
    if category_stats:
        for name, cnt in category_stats:
            lines.append(f"- {name}: {cnt} товар(ов)")
    else:
        lines.append("Категории не были переданы внешним API.")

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