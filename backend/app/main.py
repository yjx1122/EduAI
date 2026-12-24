import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import init_db
from app.core.exceptions import register_exception_handlers
from app.routers import (
    admin,
    assignments,
    auth,
    courses,
    grades,
    health,
    learning,
    predictions,
    recommendations,
    student,
    study_plans,
    submissions,
    teacher,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("eduai")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("EduAI API started, database=%s", "sqlite" if settings.is_sqlite else "mysql")
    yield


app = FastAPI(
    title="EduAI 在线教育平台 API",
    description="基于深度学习的在线教育管理系统（第一阶段：基础工程与认证）",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

for module in (health, auth, student, teacher, admin, courses, learning, recommendations, predictions,
               assignments, submissions, grades, study_plans):
    app.include_router(module.router, prefix=settings.API_V1_PREFIX)


@app.get("/", include_in_schema=False)
def root():
    return {
        "name": "EduAI API",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "%s/health" % settings.API_V1_PREFIX,
    }
