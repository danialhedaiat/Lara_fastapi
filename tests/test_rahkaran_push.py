from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.dependencies import get_db
from app.main import app
from app.services import rahkaran_push
from app.services.stock_sync import SiteProduct


def product(id, sku, manage_stock=True, stock=0, regular="100000", sale=None):
    return SiteProduct(
        id=id, parent_id=0, post_type="product", sku=sku, manage_stock=manage_stock, stock=stock,
        regular_price=Decimal(regular) if regular else None, sale_price=Decimal(sale) if sale else None,
    )


@pytest.fixture
def site(monkeypatch):
    """A fake site: products by SKU, and the updates the writer receives."""
    state = {
        "products": [
            product(1, "626", stock=5, regular="990000"),
            product(2, "627", stock=0, regular="50000"),
            product(3, "628", manage_stock=False),
        ],
        "written": [],
        "errors": [],
    }

    def load(session, skus=None):
        return [p for p in state["products"] if skus is None or p.sku in set(skus)]

    def write(session, updates):
        state["written"].append(updates)
        return len({u.product.id for u in updates}), list(state["errors"])

    monkeypatch.setattr(rahkaran_push, "load_site_products", load)
    monkeypatch.setattr(rahkaran_push, "apply_updates", write)
    monkeypatch.setattr(rahkaran_push, "reserved_by_open_orders", lambda session: {})
    monkeypatch.setattr(settings, "sync_stock_store_ids", [27, 18])
    monkeypatch.setattr(settings, "sync_reserve_open_orders", False)
    monkeypatch.setattr(settings, "sync_sale_prices", True)
    return state


def statuses(result):
    return {r["productNumber"]: r["status"] for r in result["results"]}


def test_stock_sums_stores_and_clamps(site):
    items = [
        {"productId": 16565, "productNumber": "626", "stores": {"27": 3, "18": 4}},
        {"productId": 16566, "productNumber": "627", "stores": {"27": -2, "18": 1}},
        {"productId": 16567, "productNumber": "628", "stores": {"27": 1, "18": 0}},
        {"productId": 16568, "productNumber": "999", "stores": {"27": 1, "18": 0}},
    ]
    result = rahkaran_push.apply_stock(None, items, apply=True)
    assert statuses(result) == {"626": "applied", "627": "unchanged", "628": "not_managed", "999": "not_found"}
    [updates] = site["written"]
    assert [(u.product.id, u.old, u.new) for u in updates] == [(1, 5, 7)]


def test_stores_outside_the_setting_are_ignored(site):
    item = {"productId": 1, "productNumber": "626", "stores": {"27": 5, "18": 0, "99": 100}}
    assert rahkaran_push.apply_stock(None, [item], apply=True)["results"][0]["status"] == "unchanged"


def test_broken_stores_are_invalid_and_left_alone(site):
    items = [
        {"productId": 1, "productNumber": "626"},
        {"productId": 2, "productNumber": "627", "stores": [3, 4]},
        {"productId": 3, "productNumber": "999", "stores": None},
    ]
    result = rahkaran_push.apply_stock(None, items, apply=True)
    assert statuses(result) == {"626": "invalid", "627": "invalid", "999": "not_found"}
    assert site["written"] == []


def test_dry_run_writes_nothing(site):
    item = {"productId": 1, "productNumber": "626", "stores": {"27": 1, "18": 1}}
    result = rahkaran_push.apply_stock(None, [item], apply=False)
    assert statuses(result) == {"626": "dry_run"} and site["written"] == []


def test_prices_become_toman_with_sale(site):
    items = [
        # 15% off a 9,000,000 rial product with 10% VAT: regular 990,000, sale 841,500 toman.
        {"productId": 16565, "productNumber": "626", "fee": 9000000, "discount": 1350000,
         "netOfFee": 7650000, "consumerFee": 9900000},
        {"productId": 16566, "productNumber": "627", "fee": 0, "discount": 0, "netOfFee": 0, "consumerFee": None},
        {"productId": 16567, "productNumber": "628", "removed": True},
    ]
    result = rahkaran_push.apply_prices(None, items, apply=True)
    assert statuses(result) == {"626": "applied", "627": "no_price", "628": "no_price"}
    [updates] = site["written"]
    assert {(u.field, u.new) for u in updates} == {("sale_price", Decimal(841500))}


def test_write_errors_raise_so_the_batch_is_sent_again(site):
    site["errors"].append("products 1..1: deadlock")
    item = {"productId": 1, "productNumber": "626", "stores": {"27": 1, "18": 1}}
    with pytest.raises(rahkaran_push.WriteError):
        rahkaran_push.apply_stock(None, [item], apply=True)


# --- HTTP -------------------------------------------------------------------------------


@pytest.fixture
def client(site, monkeypatch):
    monkeypatch.setattr(settings, "rahkaran_push_token", "secret")
    monkeypatch.setattr(settings, "rahkaran_push_apply", True)
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()


AUTH = {"Authorization": "Bearer secret"}


def test_token_is_required(client, monkeypatch):
    assert client.post("/rahkaran/stock", json={"items": []}).status_code == 401
    assert client.post("/rahkaran/stock", json={"items": []}, headers={"Authorization": "Bearer x"}).status_code == 401
    monkeypatch.setattr(settings, "rahkaran_push_token", "")
    assert client.post("/rahkaran/stock", json={"items": []}, headers=AUTH).status_code == 503


def test_stock_endpoint(client):
    body = {"type": "stock", "trigger": "poll", "items": [
        {"productId": 16565, "productNumber": "626", "stores": {"27": 3, "18": 4}}]}
    response = client.post("/rahkaran/stock", json=body, headers=AUTH)
    assert response.status_code == 200
    assert response.json()["results"] == [{"productId": 16565, "productNumber": "626", "status": "applied"}]


def test_write_error_answers_500(client, site):
    site["errors"].append("boom")
    body = {"items": [{"productId": 1, "productNumber": "626", "stores": {"27": 9, "18": 0}}]}
    assert client.post("/rahkaran/stock", json=body, headers=AUTH).status_code == 500


def test_prices_endpoint_and_skus(client):
    body = {"items": [{"productId": 2, "productNumber": "627", "fee": 500000, "discount": 0,
                       "netOfFee": 500000, "consumerFee": 500000}]}
    assert client.post("/rahkaran/prices", json=body, headers=AUTH).json()["results"][0]["status"] == "unchanged"
    assert client.get("/rahkaran/products/skus", headers=AUTH).json() == {"count": 3, "skus": ["626", "627", "628"]}
