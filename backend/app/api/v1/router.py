from fastapi import APIRouter

from app.api.v1.routes.auth import router as auth_router
from app.api.v1.routes.documents import router as documents_router
from app.api.v1.routes.keywords import router as keywords_router
from app.api.v1.routes.summaries import router as summaries_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth_router)
api_router.include_router(documents_router)
api_router.include_router(summaries_router)
api_router.include_router(keywords_router)
