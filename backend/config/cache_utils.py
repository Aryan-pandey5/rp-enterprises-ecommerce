"""
Central short-TTL server-side caching and invalidation utilities.
Uses versioned cache keys so filtered list endpoints invalidate atomically in O(1).
"""

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save

CATALOG_VERSION_KEY = 'rp_cache_ver_catalog'
DASHBOARD_VERSION_KEY = 'rp_cache_ver_dashboard'
GSM_PRICE_MAP_KEY = 'rp_global_gsm_price_map'

_SIGNALS_CONNECTED = False


def get_cache_version(version_key: str) -> int:
    ver = cache.get(version_key)
    if ver is None:
        cache.add(version_key, 1, timeout=None)
        ver = cache.get(version_key, 1)
    return int(ver)


def bump_cache_version(version_key: str) -> int:
    try:
        return cache.incr(version_key)
    except ValueError:
        cache.set(version_key, 2, timeout=None)
        return 2


def invalidate_catalog_cache() -> None:
    cache.delete(GSM_PRICE_MAP_KEY)
    bump_cache_version(CATALOG_VERSION_KEY)


def invalidate_dashboard_cache() -> None:
    bump_cache_version(DASHBOARD_VERSION_KEY)


def invalidate_all_store_caches() -> None:
    invalidate_catalog_cache()
    invalidate_dashboard_cache()


def get_gsm_price_map(force_refresh: bool = False) -> dict:
    """
    Returns {gsm_int: Decimal(price)} cached for 60 seconds.
    Automatically invalidated on GlobalGSMPrice mutations.
    """
    if not force_refresh:
        cached = cache.get(GSM_PRICE_MAP_KEY)
        if cached is not None:
            return cached

    from products.models import GlobalGSMPrice
    price_map = {
        row['gsm']: row['price']
        for row in GlobalGSMPrice.objects.values('gsm', 'price')
    }
    cache.set(GSM_PRICE_MAP_KEY, price_map, timeout=60)
    return price_map


def _on_catalog_change(sender, **kwargs) -> None:
    invalidate_catalog_cache()
    invalidate_dashboard_cache()


def _on_dashboard_change(sender, **kwargs) -> None:
    invalidate_dashboard_cache()


def register_cache_signals() -> None:
    """
    Connect Django ORM signals once so direct ORM writes (Django admin, tests, scripts)
    and API view writes keep server-side caches strictly coherent.
    """
    global _SIGNALS_CONNECTED
    if _SIGNALS_CONNECTED:
        return

    from django.contrib.auth.models import User
    from categories.models import Category
    from products.models import Product, ProductVariant, GlobalGSMPrice, ProductGSM
    from orders.models import Order
    from notifications.models import Notification

    for model in (Category, Product, ProductVariant, GlobalGSMPrice, ProductGSM):
        post_save.connect(_on_catalog_change, sender=model, dispatch_uid=f'cache_save_{model.__name__}')
        post_delete.connect(_on_catalog_change, sender=model, dispatch_uid=f'cache_del_{model.__name__}')

    for model in (Order, Notification, User):
        post_save.connect(_on_dashboard_change, sender=model, dispatch_uid=f'cache_save_{model.__name__}')
        post_delete.connect(_on_dashboard_change, sender=model, dispatch_uid=f'cache_del_{model.__name__}')

    _SIGNALS_CONNECTED = True
