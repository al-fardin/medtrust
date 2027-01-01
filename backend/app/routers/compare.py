from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field
from app.db import get_conn
from app.services.medex_catalog import get_medex_catalog
from app.services.medex_compare import compare_two_medicines, resolve_medicine_3tier

router = APIRouter(prefix="/compare", tags=["medicine-compare"])


@router.get("/catalog-stats")
def catalog_stats():
    conn = get_conn()
    try:
        return get_medex_catalog(conn).stats()
    finally:
        conn.close()


class CompareMedicinesIn(BaseModel):
    prescribed_medicine: str = Field(..., min_length=1, max_length=120)
    pharmacy_medicine: str = Field(..., min_length=1, max_length=120)


@router.post("/medicines")
async def compare_medicines_endpoint(payload: CompareMedicinesIn):
    conn = get_conn()
    try:
        return await compare_two_medicines(
            payload.prescribed_medicine.strip(),
            payload.pharmacy_medicine.strip(),
            conn=conn,
        )
    finally:
        conn.close()


@router.get("/lookup")
async def lookup_single_medicine(q: str):
    conn = get_conn()
    try:
        return await resolve_medicine_3tier(q.strip(), conn=conn)
    finally:
        conn.close()
