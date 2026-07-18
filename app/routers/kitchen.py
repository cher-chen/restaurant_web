from fastapi import APIRouter

router = APIRouter(prefix="/api/kitchen", tags=["kitchen"])

# TODO: 廚房出單清單 API + WebSocket 即時推播新訂單
