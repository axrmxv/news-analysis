"""Этичный HTTP-загрузчик для скрейпинга.

Гарантии (см. требования задания и ARCHITECTURE.md):
- проверяем robots.txt перед запросом (RobotFileParser);
- ставим осмысленный User-Agent;
- соблюдаем rate-limit (не чаще, чем раз в `min_interval` на хост);
- ретраи с экспоненциальным backoff на временные сетевые ошибки/5xx;
- работаем только с публичными лентами/страницами, не обходим ограничения доступа.

В тестах сеть не используется: класс легко подменяется заглушкой (см. протокол
`SupportsFetch` в pipeline), а robots/ rate-limit покрыты на уровне юнитов отдельно.
"""

from __future__ import annotations

import asyncio
import logging
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class Fetcher:
    """Асинхронный загрузчик с соблюдением robots.txt, rate-limit и ретраев."""

    def __init__(
        self,
        *,
        user_agent: str | None = None,
        min_interval: float = 1.0,
        max_retries: int = 3,
        timeout: float = 10.0,
        respect_robots: bool = True,
    ) -> None:
        self.user_agent = user_agent or get_settings().scraper_user_agent
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.respect_robots = respect_robots
        self._client = httpx.AsyncClient(
            headers={"User-Agent": self.user_agent},
            timeout=timeout,
            follow_redirects=True,
        )
        self._robots: dict[str, RobotFileParser | None] = {}
        self._last_request: dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def fetch_text(self, url: str) -> str | None:
        """Скачать URL с соблюдением правил. None — если запрещено/не удалось."""
        if self.respect_robots and not await self.allowed(url):
            logger.info("robots.txt запрещает доступ: %s", url)
            return None

        host = _host(url)
        backoff = 1.0
        for attempt in range(1, self.max_retries + 1):
            await self._respect_rate_limit(host)
            try:
                resp = await self._client.get(url)
                if resp.status_code >= 500:
                    raise httpx.HTTPStatusError(
                        "server error", request=resp.request, response=resp
                    )
                resp.raise_for_status()
                return resp.text
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if attempt == self.max_retries:
                    logger.warning("не удалось скачать %s: %s", url, exc)
                    return None
                await asyncio.sleep(backoff)
                backoff *= 2  # экспоненциальный backoff
        return None

    async def allowed(self, url: str) -> bool:
        """Разрешает ли robots.txt доступ к URL для нашего User-Agent."""
        parser = await self._robots_for(url)
        if parser is None:
            # robots.txt недоступен — действуем консервативно, но не блокируем
            # публичный контент: считаем разрешённым (как делают большинство клиентов).
            return True
        return parser.can_fetch(self.user_agent, url)

    async def _robots_for(self, url: str) -> RobotFileParser | None:
        parts = urlsplit(url)
        host = parts.netloc
        if host in self._robots:
            return self._robots[host]

        robots_url = f"{parts.scheme}://{host}/robots.txt"
        parser: RobotFileParser | None
        try:
            resp = await self._client.get(robots_url)
            if resp.status_code == 200:
                parser = RobotFileParser()
                parser.parse(resp.text.splitlines())
            else:
                parser = None
        except httpx.HTTPError:
            parser = None

        self._robots[host] = parser
        return parser

    async def _respect_rate_limit(self, host: str) -> None:
        async with self._lock:
            now = time.monotonic()
            last = self._last_request.get(host)
            if last is not None:
                wait = self.min_interval - (now - last)
                if wait > 0:
                    await asyncio.sleep(wait)
            self._last_request[host] = time.monotonic()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "Fetcher":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()


def _host(url: str) -> str:
    return urlsplit(url).netloc
