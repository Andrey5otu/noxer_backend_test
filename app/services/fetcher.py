import asyncio
import logging
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import async_session_maker
from ..models import Product, Category, ProductCategory

logger = logging.getLogger(__name__)


# ========== Разбор полей из внешнего API ==========

def _extract_title(item: Dict[str, Any]) -> str:
    """Нормализуем название товара из произвольных ключей."""
    return (
        item.get("title")
        or item.get("name")
        or item.get("product_name")
        or "Unnamed product"
    )


def _extract_price(item: Dict[str, Any]) -> Optional[float]:
    """Пытаемся аккуратно достать цену."""
    for key in ("price", "current_price", "price_value"):
        value = item.get(key)
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            # Пробуем перевести строку в число
            try:
                return float(value.replace(",", ".").strip())
            except ValueError:
                continue
    return None


def _extract_old_price(item: Dict[str, Any]) -> Optional[float]:
    """Старая цена, если есть."""
    for key in ("old_price", "base_price", "price_old"):
        value = item.get(key)
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.replace(",", ".").strip())
            except ValueError:
                continue
    return None


def _extract_main_image(item: Dict[str, Any]) -> Optional[str]:
    """Пытаемся достать основную картинку."""
    for key in ("main_image", "image", "imageUrl", "image_url"):
        value = item.get(key)
        if isinstance(value, str):
            return value

    # Иногда картинки могут быть в массиве
    images = item.get("images")
    if isinstance(images, list) and images:
        first = images[0]
        if isinstance(first, str):
            return first
        if isinstance(first, dict):
            for k in ("url", "image", "imageUrl"):
                if k in first:
                    return first[k]
    return None


def _extract_categories(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Возвращаем список категорий в максимально общем виде."""
    cats = item.get("categories") or item.get("category") or []
    if isinstance(cats, dict):
        cats = [cats]
    if not isinstance(cats, list):
        return []
    return cats


def _extract_category_id(cat: Dict[str, Any]) -> Optional[int]:
    for key in ("id", "category_id"):
        value = cat.get(key)
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)
    return None


def _extract_category_name(cat: Dict[str, Any]) -> Optional[str]:
    for key in ("name", "title"):
        value = cat.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


# ========== Основная логика обновления ==========

async def fetch_from_api(
    client: httpx.AsyncClient, url: str
) -> List[Dict[str, Any]]:
    """
    Запрос к стороннему API.
    Возвращаем список товаров или пустой список.
    """
    try:
        resp = await client.get(url, timeout=20)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        logger.error("Ошибка HTTP при запросе %s: %s", url, exc)
        return []

    try:
        data = resp.json()
    except ValueError:
        logger.error("Не удалось распарсить JSON от %s", url)
        return []

    # На случай, если API вернёт объект с ключом "items" и т.п.
    if isinstance(data, dict):
        for key in ("items", "data", "products", "results"):
            if key in data and isinstance(data[key], list):
                return data[key]
        # Если это не список и не содержит список — возвращаем пустой
        return []

    if isinstance(data, list):
        return data

    return []


async def upsert_products(
    session: AsyncSession,
    products_main: List[Dict[str, Any]],
    products_detailed: List[Dict[str, Any]],
) -> None:
    """
    Обновляем/добавляем товары и категории в базе.
    products_main — товары с главной
    products_detailed — более подробные данные (вторая ручка)
    """
    # Индексируем подробные товары по id для удобного мерджа
    detailed_by_id: Dict[Any, Dict[str, Any]] = {}
    for item in products_detailed:
        product_id = item.get("id")
        if product_id is not None:
            detailed_by_id[product_id] = item

    for item in products_main:
        product_id = item.get("id")
        if product_id is None:
            # Если нет id — пропускаем
            continue

        detailed = detailed_by_id.get(product_id, {})
        merged = {**item, **detailed}

        title = _extract_title(merged)
        price = _extract_price(merged)
        old_price = _extract_old_price(merged)
        main_image = _extract_main_image(merged)

        # Ищем существующий товар
        result = await session.execute(
            select(Product).where(Product.id == product_id)
        )
        product: Optional[Product] = result.scalar_one_or_none()

        if product is None:
            # Создаём новый товар
            product = Product(
                id=product_id,
                title=title,
                price=price,
                old_price=old_price,
                main_image=main_image,
                is_on_main=True,
                raw_data=merged,
            )
            session.add(product)
        else:
            # Обновляем существующий
            product.title = title
            product.price = price
            product.old_price = old_price
            product.main_image = main_image
            product.is_on_main = True
            product.raw_data = merged

        # Обновляем категории
        cats = _extract_categories(merged)
        product.categories.clear()

        for cat_raw in cats:
            cat_id = _extract_category_id(cat_raw)
            cat_name = _extract_category_name(cat_raw)
            if cat_id is None or cat_name is None:
                continue

            # Ищем/создаём категорию
            cat_result = await session.execute(
                select(Category).where(Category.id == cat_id)
            )
            category = cat_result.scalar_one_or_none()
            if category is None:
                category = Category(id=cat_id, name=cat_name)
                session.add(category)

            product.categories.append(category)

    await session.commit()


async def sync_once() -> None:
    """
    Один цикл синхронизации: дергаем оба эндпоинта и обновляем БД.
    """
    logger.info("Старт цикла синхронизации данных из внешнего API")

    async with httpx.AsyncClient() as client:
        main_data, detailed_data = await asyncio.gather(
            fetch_from_api(client, str(settings.PRODUCTS_ON_MAIN_URL)),
            fetch_from_api(client, str(settings.PRODUCTS_FILTER_URL)),
        )

    async with async_session_maker() as session:
        await upsert_products(session, main_data, detailed_data)

    logger.info(
        "Синхронизация завершена: с главной %d товаров, детально %d товаров",
        len(main_data),
        len(detailed_data),
    )


async def background_worker() -> None:
    """
    Бесконечный фоновый воркер.
    Работает в отдельной асинхронной задаче, не блокируя обработку запросов.
    """
    # Первый запуск — сразу после старта приложения
    while True:
        try:
            await sync_once()
        except Exception as exc:
            # Ловим любые ошибки, чтобы воркер не падал насмерть
            logger.exception("Ошибка в фоновом воркере: %s", exc)

        await asyncio.sleep(settings.FETCH_INTERVAL_SECONDS)