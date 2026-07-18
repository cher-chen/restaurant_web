"""廚房畫面的 WebSocket 推播。

同步的 API endpoint(FastAPI 會丟到 threadpool 跑)不能直接 await 廣播,
所以啟動時記下主事件迴圈,由 broadcast_threadsafe() 跨執行緒排程回去。
"""

import asyncio
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self) -> None:
        """在 app startup 時呼叫,記住主事件迴圈。"""
        self._loop = asyncio.get_running_loop()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        # 逐一送出,送失敗的連線直接移除(瀏覽器分頁關掉時很常見)
        for connection in list(self._connections):
            try:
                await connection.send_json(message)
            except Exception:
                logger.info("推播失敗,移除失效連線")
                self.disconnect(connection)

    def broadcast_threadsafe(self, message: dict[str, Any]) -> None:
        """可從同步 endpoint(threadpool)呼叫的版本。"""
        if self._loop is None:
            logger.warning("事件迴圈尚未綁定,略過推播")
            return
        asyncio.run_coroutine_threadsafe(self.broadcast(message), self._loop)

    @property
    def connection_count(self) -> int:
        return len(self._connections)


manager = ConnectionManager()
