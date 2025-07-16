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
        async with OracleDatabaseService.get_connection(pool) as connection:
            async with connection.cursor() as cursor:
                # Prepare data for bulk insert
                data =   [{"col_1": _record.col_1, "col_2": _record.col_2.__dict__} for _record in payload]

                # Use executemany for optimal bulk insert performance
                insert_sql = "INSERT INTO adolf (col_1, col_2) VALUES (:col_1, :col_2)"

                cursor.setinputsizes(col_1=oracledb.DB_TYPE_VARCHAR, col_2=oracledb.DB_TYPE_JSON)

                await cursor.executemany(insert_sql, data, batcherrors=True)

                # Commit the transaction
                await connection.commit()

                return {
                    "status": "success",
                    "records_inserted": len(payload),
                    "rows_affected": cursor.rowcount
                }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error: {str(e)}"
        )