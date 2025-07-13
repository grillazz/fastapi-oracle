from contextlib import asynccontextmanager

from fastapi import FastAPI
from app.api.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        # app.postgres_pool = await asyncpg.create_pool(
        #     dsn=postgres_dsn,
        #     min_size=5,
        #     max_size=20,
        # )
        yield
    finally:
        pass
        # await app.postgres_pool.close()

def create_app() -> FastAPI:
    app = FastAPI(
        title="Oracle Nonsense API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(health_router, prefix="/v1/public/health", tags=["Health, Public"])

    return app

app = create_app()
