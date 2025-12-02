from oracledb.pool import AsyncConnectionPool
from fastapi import APIRouter, status, Depends, HTTPException

from app.api.template import OracleRecord
from app.services.oracle import OracleDatabaseService, get_oracle_pool

router = APIRouter()


@router.get("/oracle", status_code=status.HTTP_200_OK)
async def oracle_check(pool: AsyncConnectionPool = Depends(get_oracle_pool)):
    async with OracleDatabaseService.get_connection(pool) as connection:
        async with connection.cursor() as cursor:
            await cursor.execute("select user from dual")
            results = {}
            async for result in cursor:
                results["user"] = result[0]
            return {
                "connection": str(type(connection)),
                "cursor": str(type(cursor)),
                "status": "connected",
                "database_user": results,
                "dsn": connection.dsn,
                "statement": cursor.statement,
                "pool_size": dir(connection),
                "xid": connection.xid,
                "session_id": connection.session_id,
                "is_healthy": connection.is_healthy,
                "autocommit": connection.autocommit,
            }


@router.post("/create-table/{table_name}", status_code=status.HTTP_201_CREATED)
async def create_table_endpoint(table_name: str, pool: AsyncConnectionPool = Depends(get_oracle_pool)):
    """
    Creates a table in the Oracle database based on the OracleRecord model.
    """
    try:
        result = await OracleDatabaseService.create_table(pool, table_name, OracleRecord)
        return result
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))