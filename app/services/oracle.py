from contextlib import asynccontextmanager
from typing import AsyncGenerator

from attr import define
from fastapi import FastAPI
from oracledb import create_pool_async
from oracledb.connection import AsyncConnection
from oracledb.pool import AsyncConnectionPool

@define
class OracleDatabaseService:

    pool_instance: AsyncConnectionPool | None = None

    async def create_pool(self) -> AsyncConnectionPool:
        self.pool_instance = create_pool_async(
            user="system",
            password="oracle",
            dsn="localhost/XE",
            min=5,
            max=20,
            increment=1,
        )
        return self.pool_instance
