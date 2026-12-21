import hashlib

import redis.asyncio as redis

from app import config
from app.schemas import ScreenResponse

_client = None


def _get_client():
    global _client
    if _client is None:
        _client = redis.from_url(
            config.REDIS_URL,
            socket_timeout=0.2,
            socket_connect_timeout=0.2,
            decode_responses=True,
        )
    return _client


def make_key(prompt: str, namespace: str | None = None) -> str:
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    prefix = f"ps:{config.CACHE_VERSION}"
    if namespace:
        prefix = f"{prefix}:{namespace}"
    return f"{prefix}:{digest}"


async def get_cached(
    prompt: str, namespace: str | None = None
) -> ScreenResponse | None:
    try:
        raw = await _get_client().get(make_key(prompt, namespace))
        return ScreenResponse.model_validate_json(raw) if raw else None
    except Exception:
        return None  # Redis down: treating as a miss, never break the request


async def set_cached(
    prompt: str, response: ScreenResponse, namespace: str | None = None
) -> None:
    try:
        await _get_client().set(
            make_key(prompt, namespace), response.model_dump_json(), ex=config.CACHE_TTL_S
        )
    except Exception:
        pass
