from contextlib import asynccontextmanager

from fastapi import FastAPI
from app.api.health import router as health_router
from app.api.template import router as template_router
from app.services.oracle import OracleDatabaseService

oracle_service = OracleDatabaseService()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    app.oracle_pool = await oracle_service.create_pool()
    try:
        yield
    finally:
        # Shutdown
        await app.oracle_pool.close(force=True)

def create_app() -> FastAPI:
    app = FastAPI(
        title="Oracle Nonsense API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(health_router, prefix="/v1/public/health", tags=["Health, Public"])
    app.include_router(template_router, prefix="/v1/public/template", tags=["Template, Public"])

    return app

app = create_app()


# TODO: with httpx and polyfacotry add simple locust a like solution to test performance of oracle queries sending json data