from fastapi import APIRouter

from app.api.v1 import health
from app.modules.accounts.router import router as accounts_router
from app.modules.media.router import router as media_router
from app.modules.minutes.router import router as minutes_router
from app.modules.transcripts.router import router as transcripts_router

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(accounts_router)
api_router.include_router(media_router)
api_router.include_router(minutes_router)
api_router.include_router(transcripts_router)
