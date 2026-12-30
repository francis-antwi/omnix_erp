"""Inventory background tasks."""

import logging

from celery import shared_task
from django.core.cache import cache

from apps.company.models import Company

from .services import low_stock_items

logger = logging.getLogger(__name__)


@shared_task(name="apps.inventory.tasks.check_low_stock")
def check_low_stock() -> int:
    """Create low-stock notifications for inventory managers (at most once per day per product)."""
    sent = 0
    try:
        from apps.notifications.services import notify_users_with_perm
    except Exception:  # pragma: no cover
        return 0
    for company in Company.objects.filter(is_active=True):
        try:
            items = low_stock_items(company)
        except Exception:  # pragma: no cover
            logger.exception("Low stock check failed for %s", company)
            continue
        for item in items:
            key = f"lowstock:{company.pk}:{item['product_id']}"
            if cache.get(key):
                continue
            notify_users_with_perm(
                company,
                "inventory.view",
                title="Low stock alert",
                message=f"{item['product']} ({item['sku']}) is at {item['on_hand']} {item['shortage'] and '(below reorder level ' + str(item['reorder_level']) + ')' or ''}.",
                level="warning",
                category="inventory",
                action_url="/inventory/products/",
            )
            cache.set(key, True, 60 * 60 * 12)
            sent += 1
    return sent
