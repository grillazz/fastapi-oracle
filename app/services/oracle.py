import logging
from typing import Optional
from contextlib import asynccontextmanager
from fastapi import Request, HTTPException, Depends
from starlette import status
from attr import define, field
from oracledb import create_pool_async, DatabaseError
from oracledb.pool import AsyncConnectionPool
from pydantic import BaseModel, Field
import oracledb

logger = logging.getLogger(__name__)

class SampleJSON(BaseModel):
    json_1: str = Field(..., max_length=255)
    json_2: dict[str, str]


class OracleRecord(BaseModel):
    col_1: str = Field(..., max_length=255)
    col_2: SampleJSON = Field(..., description="JSON object with string keys and values")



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

    @staticmethod
    async def prepare_bulk_data(records: list[OracleRecord]) -> list[dict]:
        """Prepare data for bulk insert operations."""
        return [{"col_1": record.col_1, "col_2": record.col_2.__dict__} for record in records]

    @staticmethod
    async def execute_bulk_insert(cursor, sql: str, data: list[dict]) -> None:
        """Execute bulk insert with proper input size configuration."""
        cursor.setinputsizes(col_1=oracledb.DB_TYPE_VARCHAR, col_2=oracledb.DB_TYPE_JSON)
        await cursor.executemany(sql, data, batcherrors=True)

    @staticmethod
    async def handle_batch_errors(cursor, connection, total_records: int) -> dict:
        """Handle batch errors and return error details or success response."""
        batch_errors = cursor.getbatcherrors()

        if batch_errors:
            await connection.rollback()

            error_details = [
                {
                    "offset": error.offset,
                    "code": error.code,
                    "message": error.message
                }
                for error in batch_errors
            ]

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": "Batch insert failed with errors",
                    "errors": error_details,
                    "failed_records": len(batch_errors),
                    "total_records": total_records
                }
            )
        else:
            await connection.commit()
            return {
                "status": "success",
                "records_inserted": total_records,
                "rows_affected": cursor.rowcount
            }

    @staticmethod
    async def bulk_insert_records(pool: AsyncConnectionPool, records: list[OracleRecord],
                                  table_name: str = "adolf") -> dict:
        """Perform bulk insert operation with error handling."""
        async with OracleDatabaseService.get_connection(pool) as connection:
            async with connection.cursor() as cursor:
                data = await OracleDatabaseService.prepare_bulk_data(records)
                insert_sql = f"INSERT INTO {table_name} (col_1, col_2) VALUES (:col_1, :col_2)"

                await OracleDatabaseService.execute_bulk_insert(cursor, insert_sql, data)
                return await OracleDatabaseService.handle_batch_errors(cursor, connection, len(records))



def get_oracle_pool(request: Request) -> AsyncConnectionPool:
    return request.app.oracle_pool