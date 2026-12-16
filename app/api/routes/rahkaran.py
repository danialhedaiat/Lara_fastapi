"""Endpoints Rahkaran FastAPI's worker calls (repository lara_rahkaran_sync).

All need ``Authorization: Bearer <RAHKARAN_PUSH_TOKEN>``; with the token unset they
answer 503. Writes happen only with ``RAHKARAN_PUSH_APPLY=true``.

* ``POST /rahkaran/stock`` and ``POST /rahkaran/prices``: one batch of changes, answered
  after the commit with one result per item (``app/services/rahkaran_push.py``). A write
  failure answers 500 so the worker sends the same batch again; batches are safe to repeat.
* ``GET /rahkaran/products/skus``: the SKUs the site sells. The worker sends only those.
"""

import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.dependencies import get_db
from app.services import rahkaran_push

router = APIRouter(prefix="/rahkaran", tags=["rahkaran"])
Db = Annotated[Session, Depends(get_db)]


def check_token(authorization: str | None = Header(default=None)) -> None:
    if not settings.rahkaran_push_token:
        raise HTTPException(status_code=503, detail="RAHKARAN_PUSH_TOKEN is not configured")
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(token.encode(), settings.rahkaran_push_token.encode()):
        raise HTTPException(status_code=401, detail="Invalid token", headers={"WWW-Authenticate": "Bearer"})


class Batch(BaseModel):
    type: str = ""
    trigger: str = ""
    serverTime: str | None = None
    items: list[dict[str, Any]] = Field(default_factory=list, max_length=5000)


def _run(fn, session: Session, batch: Batch) -> dict[str, Any]:
    try:
        result = fn(session, batch.items)
    except rahkaran_push.WriteError as exc:
        raise HTTPException(status_code=500, detail=f"not written, send again: {exc}") from exc
    result["trigger"] = batch.trigger
    return result


@router.post("/stock", dependencies=[Depends(check_token)])
def push_stock(batch: Batch, session: Db) -> dict[str, Any]:
    """Items: ``{"productId", "productNumber", "stores": {"27": 4, "18": 2}}``."""
    return _run(rahkaran_push.apply_stock, session, batch)


@router.post("/prices", dependencies=[Depends(check_token)])
def push_prices(batch: Batch, session: Db) -> dict[str, Any]:
    """Items: ``{"productId", "productNumber", "fee", "discount", "netOfFee", "consumerFee"}`` in rial."""
    return _run(rahkaran_push.apply_prices, session, batch)


@router.get("/products/skus", dependencies=[Depends(check_token)])
def products_skus(session: Db) -> dict[str, Any]:
    skus = rahkaran_push.site_skus(session)
    return {"count": len(skus), "skus": skus}
