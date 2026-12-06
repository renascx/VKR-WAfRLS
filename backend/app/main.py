import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import select

from app.api import assignments, auth, courses, notifications, tests, users
from app.core import config
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import User
from app.services import reminder_loop

log = logging.getLogger("app")


def bootstrap_admin() -> None:
    """Создаёт первого администратора из ADMIN_EMAIL / ADMIN_PASSWORD, если админов ещё нет."""
    if not config.ADMIN_EMAIL or not config.ADMIN_PASSWORD:
        return
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.role == "admin").limit(1)) is None:
            db.add(
                User(
                    email=config.ADMIN_EMAIL.strip().lower(),
                    password_hash=hash_password(config.ADMIN_PASSWORD),
                    full_name="Администратор",
                    role="admin",
                )
            )
            db.commit()
            log.info("Создан первый администратор %s", config.ADMIN_EMAIL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap_admin()
    task = asyncio.create_task(reminder_loop()) if config.REMINDERS_ENABLED else None
    yield
    if task:
        task.cancel()


app = FastAPI(
    title="Система удалённого обучения",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

for module in (auth, users, courses, assignments, tests, notifications):
    app.include_router(module.router, prefix="/api/v1")


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok"}
