from typing import Optional
from contextlib import asynccontextmanager
from fastapi import Request, HTTPException
from starlette import status
from attr import define, field
import oracledb
from oracledb import create_pool_async, DatabaseError
from oracledb.pool import AsyncConnectionPool
from whenever import Instant

from app.config import settings as global_settings
from pydantic import BaseModel

from app.services.logging import setup_structlog

logger = setup_structlog()


@define
class OracleDatabaseService:
    pool_instance: Optional[AsyncConnectionPool] = field(default=None, init=False)
    user: str = global_settings.ORACLE_USER
    password: str = global_settings.ORACLE_PASSWORD
    host: str = global_settings.ORACLE_HOST
    port: int = global_settings.ORACLE_PORT
    service_name: str = global_settings.ORACLE_SERVICE
    min_connections: int = field(default=5)
    max_connections: int = field(default=5)

    async def create_pool(self) -> AsyncConnectionPool:
        """Create and return an async connection pool."""
        if self.pool_instance is not None:
            await logger.awarning("Pool already exists, returning existing instance")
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
            )
            return self.pool_instance
        except DatabaseError as e:
            await logger.aerror(f"Failed to create Oracle connection pool: {e}")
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
            await logger.aerror(f"Database error: {e}")
            raise
        finally:
            if connection:
                await pool.release(connection)

    @staticmethod
    async def prepare_bulk_data(records: list[BaseModel]) -> list[dict]:
        """Prepare data for bulk insert operations."""

        return [
            (
                lambda json_str: {
                    "PACKAGE_ID": str(Instant.timestamp(Instant.now())),
                    "RAW_JSON": json_str,
                    "SYS_CREATED_BY": "CUUL",
                }
            )(record.model_dump_json())
            for record in records
        ]

    @staticmethod
    async def execute_bulk_insert(cursor, sql: str, data: list[dict]) -> None:
        """Execute bulk insert with proper input size configuration."""
        cursor.setinputsizes(
            PACKAGE_ID=oracledb.DB_TYPE_NUMBER,
            RAW_JSON=oracledb.DB_TYPE_CLOB,
            SYS_CREATED_BY=oracledb.DB_TYPE_NUMBER,
        )
        await cursor.executemany(sql, data, batcherrors=True)

    @staticmethod
    async def handle_batch_errors(cursor, connection, total_records: int) -> dict:
        """Handle batch errors and return error details or success response."""
        batch_errors = cursor.getbatcherrors()

        if batch_errors:
            await connection.rollback()

            error_details = [
                {"offset": error.offset, "code": error.code, "message": error.message}
                for error in batch_errors
            ]

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": "Batch insert failed with errors",
                    "errors": error_details,
                    "failed_records": len(batch_errors),
                    "total_records": total_records,
                },
            )
        else:
            await connection.commit()
            return {
                "status": "success",
                "records_inserted": total_records,
                "rows_affected": cursor.rowcount,
            }

    @staticmethod
    async def bulk_insert_records(
        pool: AsyncConnectionPool, records: list[BaseModel], table_name
    ) -> dict:
        """Perform bulk insert operation with error handling."""
        async with OracleDatabaseService.get_connection(pool) as connection:
            async with connection.cursor() as cursor:
                data = await OracleDatabaseService.prepare_bulk_data(records)
                insert_sql = f"INSERT INTO {table_name} (PACKAGE_ID, RAW_JSON, SYS_CREATED_BY) VALUES (:PACKAGE_ID, :RAW_JSON, :SYS_CREATED_BY)"

                await OracleDatabaseService.execute_bulk_insert(
                    cursor, insert_sql, data
                )
                return await OracleDatabaseService.handle_batch_errors(
                    cursor, connection, len(records)
                )


def get_oracle_pool(request: Request) -> AsyncConnectionPool:
    return request.app.oracle_pool
