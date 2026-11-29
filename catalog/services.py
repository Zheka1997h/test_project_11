"""
Сервисный слой для работы с продуктами.
Отделяет бизнес-логику от представлений (views).
Реализует низкоуровневое кеширование (Задание 4).
"""
from django.core.cache import cache
from catalog.models import Product
from config.settings import CACHE_TTL


def get_products_by_category(category_id: int) -> list:
    """
    Задание 3 + 4: Возвращает список продуктов в категории.

    Использует низкоуровневое кеширование:
    - Ключ: category_{id} (по требованию задания)
    - TTL: берётся из CACHE_TTL['category_products']
    """
    cache_key = f'category_{category_id}'

    # Пытаемся получить из Redis
    products = cache.get(cache_key)

    if products is None:
        # Данных в кэше нет — запрашиваем из БД
        products = list(
            Product.objects
            .filter(category_id=category_id, is_published=True)
            .select_related('category')
            .order_by('-created_at')
        )

        # Сохраняем в Redis с TTL
        ttl = CACHE_TTL.get('category_products', 600)
        cache.set(cache_key, products, timeout=ttl)

    return products


def get_published_products(limit: int = None) -> list:
    """Получает список опубликованных продуктов с кешированием."""
    cache_key = f'published_products_limit_{limit}'
    products = cache.get(cache_key)

    if products is None:
        queryset = Product.objects.filter(
            is_published=True
        ).select_related('category', 'owner').order_by('-created_at')

        if limit:
            queryset = queryset[:limit]

        products = list(queryset)

        ttl = CACHE_TTL.get('product_list', 300)
        cache.set(cache_key, products, timeout=ttl)

    return products


def invalidate_product_cache(product_id: int = None, category_id: int = None):
    """
    Очищает кэш при изменении продукта.
    Вызывается после create/update/delete/unpublish.
    """
    if product_id:
        cache.delete(f'product_detail_{product_id}')

    if category_id:
        cache.delete(f'category_{category_id}')

    cache.delete('published_products_limit_None')
    cache.delete('published_products_limit_5')