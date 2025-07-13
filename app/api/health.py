from typing import Annotated

import oracledb
from fastapi import APIRouter, status, Request

router = APIRouter()


@router.get("/oracle", status_code=status.HTTP_200_OK)
async def oracle_check(request: Request):
    async with request.app.oracle_pool.acquire() as connection:
        with connection.cursor() as cursor:
            await cursor.execute("select user from dual")
            results = {}
            async for result in cursor:
                results["user"] = result[0]
            return {
                "connection": str(type(connection)),
                "cursor":str(type(cursor)),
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