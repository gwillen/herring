"""
One Redis client (one connection pool) per process and URL, for Herring's own uses: the log
buffer, puzzles.redis_state (Discord status, locks, small values), the dashboard's log viewer.
A pool opens a connection only when every existing one is busy and keeps it open after, so a
process ends up holding as many connections as it ever used at once; separate pools per use
would each hold their own. Celery's broker, result backend and RedBeat use their own pools.

redis-py clients are thread-safe, and a pool notices it's in a forked child and starts afresh,
so this works in gunicorn and Celery worker processes. No Django imports: the log handler is
created while settings are still being configured.
"""
from functools import cache

from redis import Redis


@cache
def shared_redis(url):
    # Heroku's Redis uses self-signed certificates.
    ssl_kwargs = {'ssl_cert_reqs': None} if url.startswith('rediss:') else {}
    return Redis.from_url(url, **ssl_kwargs)
