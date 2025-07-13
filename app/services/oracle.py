from attr import define
from oracledb import create_pool_async
from oracledb.pool import AsyncConnectionPool

@define
class OracleDatabaseService:

    pool_instance: AsyncConnectionPool | None = None
    user: str = "system"
    password: str = "oracle"
    host: str = "localhost"
    port: int = 1521
    service_name: str = "XE"

    async def create_pool(self) -> AsyncConnectionPool:
        self.pool_instance = create_pool_async(
            user=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            service_name=self.service_name,
            min=5,
            max=20,
            increment=1,
        )
        return self.pool_instance
