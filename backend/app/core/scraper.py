"""
Curiosity Engine - Web Scraper (Stage 1)

Searches multiple free learning sources for a given topic.
Stores raw HTML + metadata for downstream processing.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from urllib.parse import quote_plus, quote

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# Prefixes users commonly type that should be stripped before building URLs
_STRIP_PREFIXES = re.compile(
    r"^(teach\s+me\s+about|teach\s+me|learn\s+about|learn|explain\s+to\s+me|"
    r"explain|what\s+is|what\s+are|tell\s+me\s+about|how\s+does|how\s+do|"
    r"how\s+to|i\s+want\s+to\s+learn|help\s+me\s+with)\s+",
    re.IGNORECASE,
)

# Direct knowledge sources (hit deterministically)
DIRECT_SOURCES = [
    {
        "name": "GeeksforGeeks",
        "url_template": "https://www.geeksforgeeks.org/{query}/",
    },
    {
        "name": "W3Schools",
        "url_template": "https://www.w3schools.com/{query}/",
    },
    {
        "name": "TutorialsPoint",
        "url_template": "https://www.tutorialspoint.com/{query}/index.htm",
    },
    {
        "name": "JavaTPoint",
        "url_template": "https://www.javatpoint.com/{query_dash}",
    },
]

# DuckDuckGo search query templates -- focused queries for lean initial scrape
DDG_QUERY_TEMPLATES = [
    "{topic} tutorial",
    "{topic} explained",
    "{topic} concepts and techniques",
]

DUCKDUCKGO_SEARCH_URL = "https://html.duckduckgo.com/html/?q={query}"


@dataclass
class ScrapedPage:
    """Raw scraped page data."""
    url: str
    title: str
    html: str
    source_name: str
    status_code: int
    content_length: int = 0
    url_hash: str = ""

    def __post_init__(self):
        self.url_hash = hashlib.md5(self.url.encode()).hexdigest()[:12]
        self.content_length = len(self.html)


@dataclass
class ScrapeResult:
    """Result of scraping a topic."""
    topic: str
    pages: list[ScrapedPage] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class WebScraper:
    """Async web scraper for free learning sources."""

    def __init__(self, timeout: int = 30, max_pages: int = 50):
        self.timeout = timeout
        self.max_pages = max_pages

    @staticmethod
    def _clean_topic(topic: str) -> str:
        """Strip common prefixes like 'teach me', 'explain', etc."""
        cleaned = _STRIP_PREFIXES.sub("", topic).strip()
        return cleaned if cleaned else topic.strip()

    async def scrape_topic(self, topic: str, redis_client=None) -> ScrapeResult:
        """
        Scrape multiple free sources for a topic.
        Uses Wikipedia API, direct source URLs, and multiple DuckDuckGo searches.
        """
        result = ScrapeResult(topic=topic)
        clean = self._clean_topic(topic)
        query_underscore = clean.lower().replace(" ", "_").replace("-", "_")
        query_dash = clean.lower().replace(" ", "-").replace("_", "-")
        seen_urls: set[str] = set()

        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=True,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        ) as client:

            # -- 1. Wikipedia via API search --
            wiki_page = await self._fetch_wikipedia(client, clean, redis_client, topic)
            if wiki_page:
                result.pages.append(wiki_page)
                seen_urls.add(wiki_page.url)

            # -- 2. Direct knowledge sources --
            for source in DIRECT_SOURCES:
                if len(result.pages) >= self.max_pages:
                    break
                url = source["url_template"].format(
                    query=query_underscore,
                    query_dash=query_dash,
                )
                if url in seen_urls:
                    continue
                page = await self._fetch_page(client, url, source["name"], redis_client, topic)
                if page:
                    result.pages.append(page)
                    seen_urls.add(url)

            # -- 3. Multiple DuckDuckGo searches for massive breadth --
            for tmpl in DDG_QUERY_TEMPLATES:
                if len(result.pages) >= self.max_pages:
                    break
                search_query = tmpl.format(topic=clean)
                try:
                    ddg_urls = await self._search_duckduckgo(client, search_query, limit=8)
                    for url in ddg_urls:
                        if len(result.pages) >= self.max_pages:
                            break
                        if url in seen_urls:
                            continue
                        if any(d in url for d in [
                            "youtube.com", "facebook.com", "instagram.com",
                            "linkedin.com", "twitter.com", "x.com", "reddit.com",
                            "quora.com", ".pdf",
                        ]):
                            continue
                        page = await self._fetch_page(client, url, "Web Search", redis_client, topic)
                        if page:
                            result.pages.append(page)
                            seen_urls.add(url)
                except Exception as e:
                    result.errors.append(f"Search failed for '{search_query}': {e}")
                    logger.debug(f"Search failed for '{search_query}': {e}")

        logger.info(f"Scraped {len(result.pages)} pages for topic '{topic}'")
        return result

    async def _fetch_wikipedia(
        self, client: httpx.AsyncClient, clean_topic: str,
        redis_client=None, topic: str = ""
    ) -> ScrapedPage | None:
        """Use Wikipedia API opensearch to find the correct article, then fetch it."""
        try:
            search_url = (
                f"https://en.wikipedia.org/w/api.php?action=opensearch"
                f"&search={quote_plus(clean_topic)}&limit=3&format=json"
            )
            resp = await client.get(search_url)
            if resp.status_code != 200:
                return None

            data = resp.json()
            if len(data) >= 4 and data[3]:
                article_url = data[3][0]
                return await self._fetch_page(client, article_url, "Wikipedia", redis_client, topic)
        except Exception as e:
            logger.debug(f"Wikipedia API search failed: {e}")

        # Fallback: try direct URL with proper encoding
        fallback_url = f"https://en.wikipedia.org/wiki/{quote(clean_topic.replace(' ', '_'))}"
        return await self._fetch_page(client, fallback_url, "Wikipedia", redis_client, topic)

    async def _fetch_page(
        self, client: httpx.AsyncClient, url: str, source_name: str,
        redis_client=None, topic: str = ""
    ) -> ScrapedPage | None:
        """Fetch a single page, optionally caching in Redis."""
        url_hash = hashlib.md5(url.encode()).hexdigest()[:12]

        if redis_client:
            cached = await redis_client.get(f"raw:{topic}:{url_hash}")
            if cached:
                logger.debug(f"Cache hit for {url}")
                return ScrapedPage(
                    url=url, title="(cached)", html=cached,
                    source_name=source_name, status_code=200,
                )

        try:
            resp = await client.get(url)
            if resp.status_code == 404:
                logger.debug(f"Skipping {url} (404 Not Found)")
                return None
            if resp.status_code != 200:
                logger.warning(f"Failed {url} (status {resp.status_code})")
                return None

            html = resp.text
            if len(html) < 500:
                return None

            soup = BeautifulSoup(html, "html.parser")
            title = soup.title.string if soup.title else url

            page = ScrapedPage(
                url=url,
                title=str(title).strip(),
                html=html,
                source_name=source_name,
                status_code=resp.status_code,
            )

            if redis_client:
                await redis_client.setex(
                    f"raw:{topic}:{url_hash}", 86400, html
                )

            return page

        except Exception as e:
            logger.debug(f"Failed to fetch {url}: {e}")
            return None

    async def _search_duckduckgo(self, client: httpx.AsyncClient, query: str, limit: int = 8) -> list[str]:
        """Extract URLs from DuckDuckGo HTML search results."""
        url = DUCKDUCKGO_SEARCH_URL.format(query=quote_plus(query))
        try:
            resp = await client.get(url)
            if resp.status_code != 200:
                logger.warning(f"DuckDuckGo search failed with status {resp.status_code}")
                return []

            soup = BeautifulSoup(resp.text, "html.parser")
            urls = []

            # DuckDuckGo HTML results
            for a in soup.find_all("a", class_="result__a", href=True):
                href = a["href"]
                if href.startswith("http") and "duckduckgo.com" not in href:
                    urls.append(href)

            # Fallback: parse redirect links
            if not urls:
                import urllib.parse
                for a in soup.find_all("a", href=True):
                    href = a["href"]
                    actual_url = None
                    if "uddg=" in href:
                        parsed = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                        if "uddg" in parsed:
                            actual_url = parsed["uddg"][0]
                    elif href.startswith("http") and "duckduckgo.com" not in href:
                        actual_url = href

                    if actual_url and actual_url.startswith("http"):
                        if not any(d in actual_url for d in [".pdf", "youtube.com", "duckduckgo.com"]):
                            urls.append(actual_url)

            # Deduplicate preserving order
            seen = set()
            unique_urls = []
            for u in urls:
                if u not in seen:
                    seen.add(u)
                    unique_urls.append(u)

            return unique_urls[:limit]
        except Exception as e:
            logger.error(f"Error parsing DuckDuckGo results: {e}")
            return []
