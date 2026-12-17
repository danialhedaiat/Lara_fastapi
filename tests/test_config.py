import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_comma_lists_from_env(monkeypatch):
    monkeypatch.setenv("SYNC_STOCK_STORE_IDS", " 27, 18 ,")
    monkeypatch.setenv("SYNC_OPEN_ORDER_STATUSES", "wc-processing, wc-on-hold")
    settings = Settings(_env_file=None)
    assert settings.sync_stock_store_ids == [27, 18]
    assert settings.sync_open_order_statuses == ["wc-processing", "wc-on-hold"]


def test_empty_list_from_env(monkeypatch):
    monkeypatch.setenv("SYNC_STOCK_STORE_IDS", "")
    assert Settings(_env_file=None).sync_stock_store_ids == []


def test_bad_store_id_stops_start(monkeypatch):
    monkeypatch.setenv("SYNC_STOCK_STORE_IDS", "27,1x")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
