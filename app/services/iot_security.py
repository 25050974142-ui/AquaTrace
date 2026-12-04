import math
import time
from collections import deque
from threading import Lock


class InMemoryRateLimiter:
    """Thread-safe sliding-window limiter for a single application process."""

    def __init__(self):
        self._requests = {}
        self._lock = Lock()
        self._operations = 0

    def retry_after(self, key, limit, window_seconds):
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit < 1
            or isinstance(window_seconds, bool)
            or not isinstance(window_seconds, (int, float))
            or not math.isfinite(window_seconds)
            or window_seconds <= 0
        ):
            raise ValueError("Konfigurasi rate limit IoT harus bernilai positif.")

        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            timestamps = self._requests.setdefault(key, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if not timestamps:
                del self._requests[key]
                timestamps = self._requests.setdefault(key, deque())

            self._operations += 1
            if self._operations % 256 == 0:
                for existing_key, existing_timestamps in list(self._requests.items()):
                    while existing_timestamps and existing_timestamps[0] <= cutoff:
                        existing_timestamps.popleft()
                    if not existing_timestamps:
                        del self._requests[existing_key]
                timestamps = self._requests.setdefault(key, deque())

            if len(timestamps) >= limit:
                return max(1, math.ceil(window_seconds - (now - timestamps[0])))
            timestamps.append(now)
        return None


def add_iot_audit_log(
    event_type,
    *,
    device_id=None,
    device_identifier=None,
    ip_address=None,
    detail=None,
):
    """Add an IoT security event to the current SQLAlchemy transaction."""
    from app import db
    from app.models import IotAuditLog

    entry = IotAuditLog(
        event_type=event_type,
        device_id=device_id,
        device_identifier=device_identifier,
        ip_address=ip_address,
        detail=detail,
    )
    db.session.add(entry)
    return entry
