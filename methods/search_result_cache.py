"""Process-local TTL result cache with per-key single-flight computation.

The cache interface intentionally stays small so a shared Redis implementation
can replace the backend without changing endpoint code.
"""
import os
import threading
import time
from concurrent.futures import Future
from typing import Any, Callable, Dict, Hashable, Tuple

try:
    from cachetools import TTLCache
except ImportError:  # Keep app startup robust if dependencies weren't installed yet.
    from collections import OrderedDict

    class TTLCache:
        """Small stdlib fallback with the subset of cachetools.TTLCache we use."""

        def __init__(self, maxsize: int, ttl: int):
            self.maxsize = maxsize
            self.ttl = ttl
            self._entries = OrderedDict()

        def __getitem__(self, key):
            value, expires_at = self._entries[key]
            if time.monotonic() >= expires_at:
                del self._entries[key]
                raise KeyError(key)
            self._entries.move_to_end(key)
            return value

        def __setitem__(self, key, value):
            self._entries[key] = (value, time.monotonic() + self.ttl)
            self._entries.move_to_end(key)
            while len(self._entries) > self.maxsize:
                self._entries.popitem(last=False)

        def __delitem__(self, key):
            del self._entries[key]

        def clear(self):
            self._entries.clear()


def _env_positive_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


class SearchResultCache:
    """A bounded TTL cache; concurrent misses for a key share one computation."""

    def __init__(self, maxsize: int = 512):
        self._maxsize = maxsize
        self._lock = threading.RLock()
        self._cache = TTLCache(maxsize=maxsize, ttl=_env_positive_int('SEARCH_CACHE_TTL_SECONDS', 120))
        self._flights: Dict[Hashable, Future] = {}
        self._ttl = _env_positive_int('SEARCH_CACHE_TTL_SECONDS', 120)

    def _sync_configured_ttl(self) -> None:
        configured_ttl = _env_positive_int('SEARCH_CACHE_TTL_SECONDS', 120)
        if configured_ttl != self._ttl:
            self._cache = TTLCache(maxsize=self._maxsize, ttl=configured_ttl)
            self._ttl = configured_ttl

    def get(self, key: Hashable) -> Any:
        """Return a live cached value or None if the key has expired/missed."""
        with self._lock:
            self._sync_configured_ttl()
            try:
                value, expires_at = self._cache[key]
            except KeyError:
                return None
            if time.monotonic() >= expires_at:
                del self._cache[key]
                return None
            return value

    def get_or_compute(self, key: Hashable, compute: Callable[[], Any]) -> Tuple[Any, bool]:
        """Return (value, hit); only one caller computes a missing key at a time."""
        with self._lock:
            self._sync_configured_ttl()
            try:
                value, expires_at = self._cache[key]
                if time.monotonic() < expires_at:
                    return value, True
                del self._cache[key]
            except KeyError:
                pass
            future = self._flights.get(key)
            if future is None:
                future = Future()
                self._flights[key] = future
                owner = True
            else:
                owner = False

        if not owner:
            return future.result(), True

        try:
            value = compute()
            positive_ttl = _env_positive_int('SEARCH_CACHE_TTL_SECONDS', 120)
            ttl = _env_positive_int('SEARCH_CACHE_NEGATIVE_TTL_SECONDS', 20) if isinstance(value, dict) and value.get('count') == 0 else positive_ttl
            with self._lock:
                self._sync_configured_ttl()
                self._cache[key] = (value, time.monotonic() + ttl)
                future.set_result(value)
            return value, False
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self._lock:
                self._flights.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()
