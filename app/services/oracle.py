import logging
from typing import Optional
from contextlib import asynccontextmanager
from fastapi import Request
from attr import define, field
from oracledb import create_pool_async, DatabaseError
from oracledb.pool import AsyncConnectionPool

logger = logging.getLogger(__name__)

@define
class OracleDatabaseService:
    pool_instance: Optional[AsyncConnectionPool] = field(default=None, init=False)
    user: str = field(default="system")
    password: str = field(default="oracle")
    host: str = field(default="localhost")
    port: int = field(default=1521)
    service_name: str = field(default="XE")
    min_connections: int = field(default=5)
    max_connections: int = field(default=20)
    increment: int = field(default=1)

    async def create_pool(self) -> AsyncConnectionPool:
        """Create and return an async connection pool."""
        if self.pool_instance is not None:
            logger.warning("Pool already exists, returning existing instance")
            return self.pool_instance

        try:
            self.pool_instance = create_pool_async(
                user=self.user,
                password=self.password,
                host=self.host,
                port=self.port,
                service_name=self.service_name,
                min=self.min_connections,
                max=self.max_connections,
                increment=self.increment,
            )
            return self.pool_instance
        except DatabaseError as e:
            logger.error(f"Failed to create Oracle connection pool: {e}")
            raise

    @staticmethod
    @asynccontextmanager
    async def get_connection(pool: AsyncConnectionPool):
        """Get a connection from the provided pool - works with dependency injection."""
        connection = None
        try:
            connection = await pool.acquire()
            yield connection
        except DatabaseError as e:
            logger.error(f"Database error: {e}")
            raise
        finally:
            if connection:
                await pool.release(connection)


def get_oracle_pool(request: Request) -> AsyncConnectionPool:
    return request.app.oracle_pool