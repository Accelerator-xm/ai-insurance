from pydantic import TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

redis_client = Redis(
    host=settings.redis.host,
    port=settings.redis.port,
    db=settings.redis.db,
    socket_connect_timeout=0.5,
    socket_timeout=0.5,
    retry=Retry(NoBackoff(), 0),
)


async def get_cache[T](key: str, schema: TypeAdapter[T]) -> T | None:
    """按响应模型读取 JSON，缓存不可用时由业务层查库。"""
    try:
        data = await redis_client.get(key)
        return schema.validate_json(data) if data is not None else None
    except (RedisError, ValidationError) as exc:
        logger.warning("读取缓存失败", error=type(exc).__name__)
        return None


async def set_cache(key: str, data: bytes, expire: int = 300) -> None:
    """写入带过期时间的 JSON 缓存。"""
    try:
        await redis_client.set(key, data, ex=expire)
    except RedisError as exc:
        logger.warning("写入缓存失败", error=type(exc).__name__)
