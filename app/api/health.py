from typing import Annotated

import oracledb
from fastapi import APIRouter, status

router = APIRouter()


@router.get("/oracle", status_code=status.HTTP_200_OK)
async def oracle_check():
    async with oracledb.connect_async(user="system", password="oracle",
                                      dsn="localhost/XE") as connection:
        with connection.cursor() as cursor:
            await cursor.execute("select user from dual")
            results = {}
            async for result in cursor:
                results["user"] = result[0]
            return {
                "status": "connected",
                "database_user": results,
                "dsn": connection.dsn,
                "statement": cursor.statement
            }