from decimal import Decimal

import pytest

from app.services.rahkaran import RahkaranClient, RahkaranError, _payment_provider


# Gateway ids seen on the site's paid orders.
@pytest.mark.parametrize(
    ("gateway", "provider"),
    [
        ("mellat", None),
        ("bankmellat", None),
        ("WC_Gateway_SnappPay", "SNAPP-PAY"),
        ("snapppay", "SNAPP-PAY"),
        ("WC_ZarinPlus", "ZARINPLUS"),
        ("WC_ZarinPlus_ewano", "ZARINPLUS"),
        ("keepa_cpg_2Jg4", "Kipaa"),
        ("pa_ozone", "OZON"),
        ("basalam payment method", "BASALAM"),
    ],
)
def test_known_gateways(gateway, provider):
    assert _payment_provider({"payment_method": gateway}, Decimal(1000)) == provider


@pytest.mark.parametrize("gateway", ["payzito", "", None])
def test_unknown_gateway_is_an_error(gateway):
    with pytest.raises(RahkaranError, match="Unknown payment method"):
        _payment_provider({"payment_method": gateway}, Decimal(1000))


def test_free_order_needs_no_gateway():
    assert _payment_provider({"payment_method": ""}, Decimal(0)) is None


def test_unknown_gateway_stops_before_rahkaran_is_called(monkeypatch):
    client = RahkaranClient()
    monkeypatch.setattr(client, "_login", lambda: pytest.fail("Rahkaran was called"))
    order = {"id": 1, "total": "100", "payment_method": "payzito",
             "line_items": [{"sku": "626", "quantity": 1, "total": "100"}]}
    with pytest.raises(RahkaranError, match="payzito"):
        client.create_invoice(order)


def test_payment_kinds_sent_to_rahkaran():
    client = RahkaranClient()
    bank, _ = client._payment({"id": 1, "payment_method": "mellat"}, Decimal(1000), "2026-12-21")
    third_party, _ = client._payment({"id": 1, "payment_method": "snapppay"}, Decimal(1000), "2026-12-21")
    assert bank["key"] == "EReceipt"
    assert third_party["key"] == "ThirdPartyCoupon" and third_party["attr"]["couponType"] == "SNAPP-PAY"
