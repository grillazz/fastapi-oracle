from typing import List, Dict

import oracledb
from fastapi import APIRouter, status, Depends, HTTPException
from pydantic import BaseModel, Field
from oracledb.pool import AsyncConnectionPool
from app.services.oracle import get_oracle_pool, OracleDatabaseService

class SampleJSON(BaseModel):
    json_1: str = Field(..., max_length=255)
    json_2: dict[str, str]


class OracleRecord(BaseModel):
    col_1: str = Field(..., max_length=255)
    col_2: SampleJSON = Field(..., description="JSON object with string keys and values")




router = APIRouter()


@router.post("/oracle/bulk-insert", status_code=status.HTTP_201_CREATED)
async def bulk_insert_oracle(
        payload: list[OracleRecord],
        pool: AsyncConnectionPool = Depends(get_oracle_pool)
):
    try:
        return await OracleDatabaseService.bulk_insert_records(pool, payload)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error: {str(e)}"
        )