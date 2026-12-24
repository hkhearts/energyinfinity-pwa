"""Shared runtime dependencies (ephemeral document store, rate limiter)."""

from collections import defaultdict, deque
import time
from typing import Deque, Dict

from app.config.settings import get_settings
from app.services.cad_dwg_converter import EphemeralCadStore
from app.services.file_security import EphemeralDocumentStore

_settings = get_settings()
document_store = EphemeralDocumentStore(ttl_seconds=_settings.temp_file_ttl_seconds)
cad_store = EphemeralCadStore(ttl_seconds=max(1800, _settings.temp_file_ttl_seconds))


class SlidingWindowRateLimiter:
    """In-memory per-IP rate limiter to protect OCR and report endpoints."""

    def __init__(self, max_requests_per_minute: int) -> None:
        self.max_requests = max_requests_per_minute
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def allow(self, client_key: str) -> bool:
        now = time.time()
        window_start = now - 60.0
        q = self._hits[client_key]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self.max_requests:
            return False
        q.append(now)
        return True
