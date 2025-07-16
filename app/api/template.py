from typing import List, Dict
from fastapi import APIRouter, status, Depends, HTTPException
from pydantic import BaseModel, Field
from oracledb.pool import AsyncConnectionPool
from app.services.oracle import get_oracle_pool, OracleDatabaseService


class OracleRecord(BaseModel):
    col_1: str = Field(..., max_length=255)
    col_2: str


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
                data =   [_record.__dict__ for _record in payload]

                # Use executemany for optimal bulk insert performance
                insert_sql = "INSERT INTO adolf (col_1, col_2) VALUES (:col_1, :col_2)"
                await cursor.executemany(insert_sql, data)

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