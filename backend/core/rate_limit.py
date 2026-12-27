"""Redis-backed request rate limiter dependency compatible with all FastAPI versions."""

import redis.asyncio as redis
from fastapi import HTTPException, Request, status

_redis_client: redis.Redis | None = None

_INCR_WITH_EXPIRE_LUA = """
local current = redis.call("INCR", KEYS[1])
if current == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end
return current
"""


def init_rate_limiter(client: redis.Redis) -> None:
    global _redis_client
    _redis_client = client


def close_rate_limiter() -> None:
    global _redis_client
    _redis_client = None


class RateLimiter:
    def __init__(self, times: int = 10, seconds: int = 60):
        self.times = times
        self.seconds = seconds

    async def __call__(self, request: Request) -> None:
        if _redis_client is None:
            return
        client_host = request.client.host if request.client else "unknown"
        route_key = f"{request.method}:{request.url.path}"
        key = f"rate_limit:{route_key}:{client_host}"
        count = int(await _redis_client.eval(_INCR_WITH_EXPIRE_LUA, 1, key, self.seconds))
        if count > self.times:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too Many Requests",
                headers={"Retry-After": str(self.seconds)},
            )
