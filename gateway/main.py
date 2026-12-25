import os
import logging
import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

CATALOG_URL = os.getenv("CATALOG_URL", "http://catalog:8000")

logger = logging.getLogger(__name__)

app = FastAPI()


class ItemIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)
    quantity: int = Field(ge=0)


class ItemPatch(BaseModel):
    quantity: int = Field(ge=0)


async def forward(method, path, payload=None):
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=2.0, read=5.0)) as client:
            response = await client.request(
                method, CATALOG_URL + path, json=payload
            )
        if response.status_code < 500:
            return JSONResponse(
                status_code=response.status_code,
                content=response.json()
            )
        logger.warning(f"Catalog returned {response.status_code} for {method} {path}")
        raise HTTPException(status_code=502, detail="Сервис каталога вернул ошибку.")

    except httpx.ConnectTimeout:
        logger.warning(f"Connect timeout to catalog on {method} {path}")
        raise HTTPException(status_code=503, detail="Сервис каталога временно недоступен. Повторите запрос позже.")

    except httpx.TimeoutException:
        logger.warning(f"Read timeout from catalog on {method} {path}")
        raise HTTPException(status_code=504, detail="Сервис каталога не ответил вовремя. Повторите запрос позже.")

    except (httpx.RequestError, ValueError):
        logger.error(f"Request error to catalog on {method} {path}")
        raise HTTPException(status_code=503, detail="Сервис каталога недоступен.")


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/items")
async def items(min_quantity: int = Query(default=None, ge=0)):
    url = "/items"
    if min_quantity is not None:
        url += f"?min_quantity={min_quantity}"
    return await forward("GET", url)


@app.post("/api/items")
async def add_item(item: ItemIn):
    return await forward("POST", "/items", item.model_dump())


@app.patch("/api/items/{item_id}")
async def patch_item(item_id: int, patch: ItemPatch):
    """Проксирование PATCH (Задание 1)"""
    return await forward("PATCH", f"/items/{item_id}", patch.model_dump())


@app.get("/api/status")
async def system_status():
    """Диагностика всей цепочки сервисов (Задание 4)"""
    status = {"gateway": "ok", "catalog": "unknown", "database": "unknown"}

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(CATALOG_URL + "/healthz")

        if resp.status_code == 200:
            status["catalog"] = "ok"
            status["database"] = "ok"
        else:
            status["catalog"] = "error"

    except Exception:
        status["catalog"] = "unavailable"

    return status