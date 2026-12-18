"""CineNexus catalogue and private membership application."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractContextManager, asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import contextmanager_in_threadpool, run_in_threadpool
from pymongo.database import Database

from backend import analytics, movies, people, search, works
from backend.accounts.api import configure, create_membership
from backend.accounts.schema import prepare
from backend.errors import RESPONSES, register_errors
from backend.storage import DB
from etl.load.mongodb_connection import database

PREFIX = "/api/v1"


def create_app(*, db_provider: Callable[[], AbstractContextManager[Database]] = database) -> FastAPI:
    """Build the application without opening files, sockets or database clients."""
    membership = create_membership()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with contextmanager_in_threadpool(db_provider()) as db:
            if db_provider is database:
                await run_in_threadpool(prepare, db)
            await run_in_threadpool(configure, membership, db)
            app.state.db = db
            try:
                yield
            finally:
                del membership.state.db
                del app.state.db

    api = FastAPI(
        lifespan=lifespan,
        responses=RESPONSES,
        title="CineNexus API",
        version="1.0.0",
        description=(
            "Film, kişi, kitap ve müzik kataloğu. Yalnızca okuma işlemleri sunulur. "
            "Yerel kişisel katalog IMDb ve Wikidata verileri içerir. [Üyelik API](/api/v1/auth/docs)"
        ),
        swagger_ui_parameters={"displayRequestDuration": True, "validatorUrl": None},
    )

    register_errors(api)

    @api.get("/health", tags=["Servis"], summary="Uygulamanın çalıştığını denetle")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @api.get("/ready", tags=["Servis"], summary="MongoDB bağlantısını doğrula")
    def ready(db: DB) -> dict[str, str]:
        db.command("ping")
        return {"status": "ready"}

    api.include_router(movies.router, prefix=PREFIX)
    api.include_router(people.router, prefix=PREFIX)
    api.include_router(works.router, prefix=PREFIX)
    api.include_router(search.router, prefix=PREFIX)
    api.include_router(analytics.router, prefix=PREFIX)
    api.mount(PREFIX + "/auth", membership)
    return api


app = create_app()
