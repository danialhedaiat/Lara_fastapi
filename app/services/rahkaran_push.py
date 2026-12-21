"""Stock and prices pushed by Rahkaran FastAPI's worker (repository lara_rahkaran_sync).

The worker reads Rahkaran's database and sends only what changed. This module turns one
message into WooCommerce updates with the same rules as the pull sync in
``stock_sync.py`` and writes them with ``wc_db_writer.apply_updates``:

* stock: the site quantity is the sum of the stores in ``SYNC_STOCK_STORE_IDS``, never
  below 0, minus open orders when ``SYNC_RESERVE_OPEN_ORDERS`` is on. A stock item carries
  every store of its product, so the sum never mixes old and new values.
* prices: each item has the same fields as ESales ``/price`` (rial) and goes through
  ``shop_price``; sale prices follow ``SYNC_SALE_PRICES``.

Every item gets a result, keyed by Rahkaran ``productId``:
``applied``, ``unchanged``, ``dry_run`` (``RAHKARAN_PUSH_APPLY`` off), ``not_found`` (no
site product has this SKU), ``not_managed`` (stock not managed on the site),
``no_price`` (no usable price; the site price is left alone) or ``invalid`` (``stores`` is
missing or broken; the site stock is left alone).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.stock_sync import (
    SiteProduct,
    Update,
    diff_prices,
    diff_stock,
    load_site_products,
    reserved_by_open_orders,
    shop_price,
    stock_store_ids,
    to_decimal,
)
from app.services.wc_db_writer import apply_updates


class WriteError(RuntimeError):
    """Some chunks were not written; the sender should send the same message again."""


def _sku(item: dict[str, Any]) -> str:
    return str(item.get("productNumber") or "").strip()


def stock_quantity(item: dict[str, Any], stores: list[int]) -> int | None:
    """Site quantity for one pushed item: configured stores summed, then clamped at 0."""
    values = item.get("stores")
    if not isinstance(values, dict):
        return None
    total = Decimal(0)
    for store in stores:
        total += to_decimal(values.get(str(store), values.get(store))) or Decimal(0)
    return max(0, int(total))


def _write(session: Session, updates: list[Update], apply: bool) -> int:
    if not apply or not updates:
        return 0
    written, errors = apply_updates(session, updates)
    if errors:
        raise WriteError("; ".join(errors[:5]))
    return written


def _results(
    items: list[dict[str, Any]], products: list[SiteProduct], updates: list[Update], apply: bool, skip
) -> list[dict[str, Any]]:
    """One result per item. ``skip(item, product)`` returns a status that ends the check."""
    product_by_sku = {p.sku: p for p in products}
    changed_ids = {u.product.id for u in updates}
    out = []
    for item in items:
        result: dict[str, Any] = {"productId": item.get("productId"), "productNumber": _sku(item)}
        product = product_by_sku.get(_sku(item))
        status = "not_found" if product is None else skip(item, product)
        if status is None:
            changed = product.id in changed_ids
            status = ("applied" if apply else "dry_run") if changed else "unchanged"
        result["status"] = status
        out.append(result)
    return out


def apply_stock(session: Session, items: list[dict[str, Any]], apply: bool | None = None) -> dict[str, Any]:
    apply = settings.rahkaran_push_apply if apply is None else apply
    stores = stock_store_ids()
    quantities = {
        _sku(i): q for i in items if _sku(i) and (q := stock_quantity(i, stores)) is not None
    }
    products = load_site_products(session, {_sku(i) for i in items if _sku(i)})
    managed = [p for p in products if p.manage_stock]
    reserved = reserved_by_open_orders(session) if settings.sync_reserve_open_orders else {}
    updates = diff_stock(managed, quantities, reserved)
    written = _write(session, updates, apply)

    def skip(item, product):
        if _sku(item) not in quantities:
            return "invalid"
        return None if product.manage_stock else "not_managed"

    results = _results(items, products, updates, apply, skip)
    return {"applied": apply, "stores": stores, "products_written": written, "results": results}


def apply_prices(session: Session, items: list[dict[str, Any]], apply: bool | None = None) -> dict[str, Any]:
    apply = settings.rahkaran_push_apply if apply is None else apply
    prices = {}
    for item in items:
        price = None if item.get("removed") else shop_price(item)
        if _sku(item) and price is not None:
            prices[_sku(item)] = price
    products = load_site_products(session, {_sku(i) for i in items if _sku(i)})
    updates = diff_prices(products, prices)
    written = _write(session, updates, apply)

    def skip(item, _product):
        return None if _sku(item) in prices else "no_price"

    results = _results(items, products, updates, apply, skip)
    return {"applied": apply, "products_written": written, "results": results}


def site_skus(session: Session) -> list[str]:
    """Every SKU the site sells (published or private products and variations)."""
    return sorted({p.sku for p in load_site_products(session)})
