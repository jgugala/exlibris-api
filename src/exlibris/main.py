from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from exlibris.config import Settings
from exlibris.database import create_db_engine
from exlibris.routers import admin, auth, books, health, me, shelf


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Read once at startup: invalid or missing settings (e.g. JWT_SECRET) stop the app here.
    settings = Settings()
    # The schema is applied beforehand with `alembic upgrade head` (ADR 0008).
    engine = create_db_engine(settings.database_url)
    try:
        app.state.settings = settings
        app.state.engine = engine
        app.state.session_factory = sessionmaker(engine)
        yield
    finally:
        engine.dispose()


app = FastAPI(title="Ex Libris API", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(me.router)
app.include_router(shelf.router)
app.include_router(books.router)
app.include_router(admin.router)
