"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1.endpoints import answers, auth, health, research, sources, verifications

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(sources.router)
api_router.include_router(answers.router)
api_router.include_router(verifications.router)
api_router.include_router(research.router)
